# Gold-v1 labelling plan

Date: 2026-12-11. Version 0.1.2. Status: plan for the build that started on 3 Dec 2026, when the owner lifted the build freeze (baseline 7 of 8; docs/build/MISSION.md). A plan, not labels. Every number is an engineering proposal; each one says whether it is measured (and where), computed (and how) or assumed (and why). Review loop 1 of 4 Dec 2026 is applied (journal 0.1.1). The owner's answer of 11 Dec 2026 on the two 59.94 fps recordings and two notes of the second independent check are applied (journal 0.1.2).

This page is generated from `config/gold_v1/*.yaml` and `results/gold_test/*.json` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/doc_template.md`). Do not edit it by hand. Its sister page is the labelling guide, `docs/data/gold_v1_guide.md`.

## 0. What this page is

The gold-v1 labelling plan: the hand-labelled test sets that every acceptance test of the project reads. For each set this pack fixes which labels, how many (from the statistics of the test, not from round numbers), sampled how, labelled by whom with which tool and rules, checked how, frozen how, in what order, and how many hours of the owner's time it costs. The pack holds no label, no game key and no clip path: those stay private.

Asked by: Board of 20 Oct 2026: baseline 7 = the gold-v1 labelling plan. Phase gate P0.9 (labelling guide, tool chosen, game list); P1 starts when gold-v1 is labelled.

The rule of the plan: A test may only claim what its labels can show. Every number that a gate reads is stated with the labels behind it, the clusters they came from and the bound they support. The owner's time is the scarcest resource: a label is asked for only when a named test reads it, and the labels that open the most tests come first.

How to read it. Sections 1 and 2 are the check-in: the totals, what the first ten hours buy, the order and the games. Section 17 holds the questions, with the state of each (answered, with the date; answered with a to-do; or open) and the to-dos, and section 18 the edits the plan asks of other documents. Everything between is reference: the statistics (4), the table that ties every test to its labels (5), the sets one by one (6 to 8, in short; the full records are in `docs/data/gold_v1_sets.md`), quality control (9), protocol and tools (10), the freeze (11), truth that replaces labels (12), the budget (13), the cut list (14), what the real pool showed (15) and the acceptance of the pack itself (16).

Games appear by code only (G01 to G17 are the games of gold-v1, G18 to G24 the interim games that hold gold v0, G25 to G36 the development pool as drawn; G37 and G38 are the two 59.94 fps recordings added on 11 Dec 2026: G37 is held out and shows the game G05, G38 is a training game of the development pool). Units are seconds, metres, frames and hours of Aldemir's active time.

Terms:

- **Label.** One stored decision about one unit (a box, a frame class, an event time, a tag).
- **Gold label.** A label the owner made or confirmed. Nothing else is gold (OD-GL-1).
- **Pre-label.** A value the session writes before the owner looks. It is a proposal and is stored apart (R-HR-16).
- **Cluster.** Labels that share a cause of error and so are not independent - a clip, a possession, a clock run, a game.
- **Effective n.** Labels divided by the design effect. Every interval and every sample size uses the effective n.
- **Census.** Every unit inside the chosen clusters is labelled. There is no sampling error inside them, only between them.
- **Core game.** One of the three fully labelled games of the gold-v1 definition.
- **Hold game.** The unseen game. It is labelled last and the system reads it once per release candidate.
- **Light game.** A game that gives labels to one set only, because cheap pre-labels exist for it (clock maps, gold v0).
- **Development set.** Labels used to tune a threshold or fit a parameter. Split from gold by game; never called gold.
- **Interim game.** A recording that holds items of the frozen gold v0 (R-VA-17) and has no role in gold-v1. It is held out like a coded game; no part of gold-v1 draws from it.
- **Development pool.** Every recording that shows no held-out game. It holds no gold item of any version, so no gold-v1 code and no item of gold v0, and it is no second recording of a game that does (12 by the draw of 4 Dec 2026; 13 since 11 Dec 2026). The draw split the 12 once, by game, into 7 training games and 5 holdout games (docs/build/ARCHITECTURE.md section 4.1); a recording added later is a training game when the owner says so (G38, the eighth). Models are trained and tuned on the training games; bake-off pass marks are judged on the holdout games; the scoreboard is read on gold.
- **Held-out game.** A game of the private register. No clip of it, from any recording of it, may be used to train, tune or choose a model, a threshold or a feature. The register holds 25 recordings of 24 games. 24 recordings carry every gold item there is, the 17 coded games of gold-v1 (core, hold, extra, light, source tier) and the 7 interim games of gold v0. The 25th is G37 (role frame_rate_tier, since 11 Dec 2026), the 59.94 fps recording of the game that is G05, which carries no gold item yet. No other recording carries a gold item.
- **Build rule.** The acceptance rule of docs/build/MISSION.md (games as the sampling unit, the bound at the target itself). Gold-v1 cannot meet it for any layer; statistics.build_rule says what each target would need.

Every number says where it comes from. An evidence text starts with one of these tags:

- `measured`: on our own data; names the file or the session it came from
- `calc`: computed with tools/specgen/gold/power.py; names the call
- `assumed`: not measured; says why this value and which measurement replaces it
- `decision`: a recorded decision (K01-K29, D01-D45, an owner answer)
- `requirement`: a live-requirement id or a baseline acceptance id
- `config`: mirrors a value of another config file of the repo
- `definition`: true by construction (a rule of this pack)
- `published`: an outside source with a citation (the list is in the private research file, section Sources)

## 1. The plan in one screen

| Schedule | Sets | Labels | Active hours | Re-show hours | Clock hours | Weeks at 2 h | at 5 h | at 10 h |
|---|---|---|---|---|---|---|---|---|
| Minimum: opens G1 to G8 on the three core games | 16 | 170,409 | 54.24 | 4.24 | 66.6 | 33.3 | 13.3 | 6.7 |
| Minimum, only the parts a gate reads | 16 | - | 46.22 | - | 56.7 | 28.4 | 11.3 | 5.7 |
| Full plan: every set | 32 | 183,001 | 119.84 | 12.28 | 150.1 | 75.0 | 30.0 | 15.0 |
| The hold game G04, after the freeze of gold-v1.0 (in neither schedule) | 14 | - | 9.95 | - | 11.4 | 5.7 | 2.3 | 1.1 |
| Stage 2, only on its trigger (in neither schedule) | 2 | - | 5.13 | - | - | - | - | - |

Filled on 4 Dec 2026 from the records of pack 0.1.1 (gllib.py --budget; results/gold_test/budget.json). Active hours are the owner's time with the pre-labelling the records allow and no more. Session time is not in these figures. Work marked stage 2 waits for a trigger and is in neither schedule (stage_2); the dropped set GS-VIS-06 is in neither; the hold game has a line of its own (hold_game). Before review loop 1 (pack 0.1.0): minimum 15 sets, 56.65 h active, 69.5 h on the clock; full 33 sets, 124.44 h active, 155.8 h on the clock. Pack 0.1.2 (11 Dec 2026) changes no figure: no label set draws from the two recordings added after the draw.

Active hours are Aldemir's own time with the pre-labelling the records allow and no more. Clock hours add 15 % for pauses and tool friction (`overhead_share`, measured on his turnover pass) and the blind re-show (5 % of the items, at least 60 per set). Session time is not in these figures. Of the 183,001 labels, 145,350 are player-frames of the dense identity tracks: truth read off tracks he has verified, not single decisions. The labels he makes or confirms one by one are 37,651.

Per area, before the overlap credit: vision sets 10 sets, 165,678 labels, 41.59 h; state sets 8 sets, 10,004 labels, 27.17 h; tactics sets 14 sets, 7,319 labels, 52.39 h.

### What the first ten hours buy

The first 10 clock hours are 5 weeks at 2 h a week and 2 weeks at 5 h. In the order of the plan they buy:

1. **GS-VIS-09 Floor points and court mapping error**: finished at 4.3 clock hours. Buys: G8: mapping error (L1 of the build); the rim as a detection class (L2).
2. **GS-VIS-01 Person boxes and non-player exclusion**: about 95 % done at 10 clock hours (it ends at 10.3). It buys, when finished: G1 recall, precision and the person filter; the boxes that GS-VIS-02 and GS-VIS-03 read.

Why these come first:

- Order 1: floor points: the first 294 stills of the gold-frame list, with the rim on the same stills. L1 (court registration) is what every position rests on, and the pipeline is registering courts now. A still that is a replay or a close-up is rejected with one key at the draw, so no census of camera segments has to come first
- Order 2: person boxes, stage 1: the first 367 stills (5.0 h). The L2 truth for players, and the frame of the pose and team sets. Stage 2 (the other 368 stills, 4.5 h) is outside the schedules until its trigger (OQ-V1, OQ-V8)

### The order, and what each step unlocks

Order 1 is labelled first. Since 0.1.1 the order follows the milestones of the build (docs/build/MISSION.md; section build of this file): first the truth of the layers the pipeline is being built on now (M0: L1 floor points, L2 boxes, L3 tracks), then the check of the first external truth (M1: the play-by-play shot location), then the only gold that exists (turnovers), then identity (M2), ball (L5), state (M3) and the tactics sets. One set does not follow this rule: the shot-type set (GS-VIS-11), whose sampled instants are the hand-checked sample of L0, stays at order 17 and outside the minimum schedule, where the owner put it on 3 Dec (OQ-GL-12), until he answers OQ-GL-23. Inside a milestone a set comes earlier when it (a) defines the sampling frame of other sets, (b) is cheap and opens a number that later numbers need, or (c) measures an input that decides whether a costly set is worth labelling. A set that rides on the items of another set comes after it (budget.passes). The table with hours, weeks and what each step unlocks is results/gold_test/budget.json, sets.

| Order | Set | Gate or phase | Minimum | Tier | Labels | Active h | Clock h so far | Week at 2 h | at 5 h | at 10 h | Unlocks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GS-VIS-09 Floor points and court mapping error | G8 | yes | 95 % | 5,255 | 3.56 | 4.3 | 2.1 | 0.9 | 0.4 | G8: mapping error (L1 of the build); the rim as a detection class (L2) |
| 2 | GS-VIS-01 Person boxes and non-player exclusion | G1 | yes | 95 % | 2,617 | 5.00 | 10.3 | 5.1 | 2.1 | 1.0 | G1 recall, precision and the person filter; the boxes that GS-VIS-02 and GS-VIS-03 read |
| 3 | GS-VIS-10 Track clips for tracking scores | G8 | yes | 95 % | 74 | 1.77 | 12.4 | 6.2 | 2.5 | 1.2 | G8: HOTA, and the L3 numbers of the build (track purity, breaks per minute); the tracking scores that every model version prints (R-VA-04) |
| 4 | GS-TAC-12 Named-spot checks on film | baseline 1 | yes | 95 % | 293 | 1.24 | 14.3 | 7.2 | 2.9 | 1.4 | milestone M1 of the build: the play-by-play shot location may be read as truth (side and court end of each provider checked on film); R-PC-23: the spot shooting map may be built from play-by-play coordinates |
| 5 | GS-TAC-01 Turnovers (gold v0 into v1) | P2 |  | 95 % | 268 | 1.40 | 16.6 | 8.3 | 3.3 | 1.7 | gold v0 becomes gold: the only set that exists is finished in about 55 minutes; R-EV-30: the turnover and steal attribution audit |
| 6 | GS-VIS-05 Jersey numbers and the readable share | G3 | yes | 99 % | 755 | 6.29 | 24.3 | 12.1 | 4.9 | 2.4 | the decision on the dense identity set (OQ-GL-1); the cue profile of the identity harness (identity_pack OQ-3) |
| 7 | GS-STA-08 Substitution times and lineups from video | G3 | yes | 99 % | 259 | 2.03 | 27.1 | 13.5 | 5.4 | 2.7 | the third identity input: substitution time in the feed against video (sub_window_s); R-SY-16 lineups from video |
| 8 | GS-VIS-02 Orientation slices and torso facing | G1 | yes | 95 % | 2,835 | 3.75 | 31.6 | 15.8 | 6.3 | 3.2 | G1: recall in every orientation slice; the slice label that GS-VIS-04 reads for coverage per slice |
| 9 | GS-VIS-03 Team labels by jersey pairing | G2 | yes | 95 % | 3,542 | 1.18 | 33.1 | 16.6 | 6.6 | 3.3 | G2 team assignment; the jersey pairing of every recording, which the game draw needs |
| 10 | GS-VIS-04 Identity player-frames | G3 | yes | 99 % | 145,350 | 7.88 | 42.6 | 21.3 | 8.5 | 4.3 | G3 (zero wrong locked labels, with its exposure); the coverage target of the identity metric (OD-GL-3) |
| 11 | GS-VIS-07 Ball on sampled frames | G4 | yes | 95 % | 392 | 1.31 | 44.3 | 22.1 | 8.9 | 4.4 | G4: ball recall, precision, holder and state |
| 12 | GS-VIS-08 Ball event times, touches and rim contact | G4 | yes | 95 % | 588 | 5.11 | 50.5 | 25.3 | 10.1 | 5.1 | G4: event times and dribble count; the touch record of R-EV-04 |
| 13 | GS-STA-01 Game clock and scorebug | G5 | yes | 99 % | 3,534 | 7.44 | 59.5 | 29.7 | 11.9 | 5.9 | G5 clock (R-SR-01); live_state acceptance ACC-LS-G1 on film |
| 14 | GS-STA-03 Make frames | G5 | yes | 99 % | 273 | 0.95 | 60.8 | 30.4 | 12.2 | 6.1 | G5: make frame (R-MB-04, K07); live-state ACC-LS-G2 on film and the measured make-confirm delay |
| 15 | GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | G5 | yes | 99 % | 1,058 | 2.28 | 63.6 | 31.8 | 12.7 | 6.4 | G5 sync (R-SY-02); lag-corrected state times (R-SY-14) and the window parameters of the live-state pack (make_confirm_window_s, the team-foul window) |
| 16 | GS-STA-04 Ball-control state, possessions and frontcourt status | G6 | yes | 99 % | 1,063 | 3.13 | 67.5 | 33.8 | 13.5 | 6.8 | G6: control state and basket attacked; frontcourt status and the backcourt count (R-MD-26, R-SR-18) |
| 17 | GS-VIS-11 Camera shot type, replays and stat graphics | P1 |  | 95 % | 4,270 | 5.73 | 74.4 | 37.2 | 14.9 | 7.4 | R-VI-03: the main-camera filter every vision gate stands on; replay recall for the state record and the live-state replay guard |
| 18 | GS-STA-05 Whistles, call latency and audio events | G7 | yes | 99 % | 2,521 | 3.57 | 78.7 | 39.3 | 15.7 | 7.9 | G7: whistle recall, precision and onset (R-RF-01); whistle onsets as anchors of the clock map (the merged row R-MM-03) |
| 19 | GS-TAC-02 Screens (atomic tags) | P3 |  | 95 % | 500 | 14.92 | 97.2 | 48.6 | 19.4 | 9.7 | R-ST-02: the screen detector on film (the movement grammar's largest open item: ball-screen recall); K04: the gate that lets fine coverages be shown |
| 20 | GS-TAC-08 Scheme state per possession (the possession census) | P4 |  | 95 % | 675 | 3.62 | 101.6 | 50.8 | 20.3 | 10.2 | the scheme state of every second of five games (R-DF-05, R-DF-12); the lists of post, lob, zone and press possessions that four other sets draw from |
| 21 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | P1 |  | 99 % | 608 | 4.13 | 106.7 | 53.4 | 21.3 | 10.7 | free-throw and throw-in formations (R-DT-13, R-DT-14); the special-situation layer (R-ST-23) |
| 22 | GS-STA-06 Officials, signals and calls | P2 |  | 95 % | 688 | 3.64 | 111.1 | 55.6 | 22.2 | 11.1 | officials' roles and rotations (R-DT-12, K24); signal and mechanism rows of P2 |
| 23 | GS-TAC-04 Ball actions (passes, drives, shots, dribble moves) | P2 |  | 95 % | 882 | 3.87 | 115.8 | 57.9 | 23.2 | 11.6 | R-EV-02, R-EV-06: passes and drives on film, the base of every chance row of P3; the ball-actions family of the movement grammar (baseline 2) |
| 24 | GS-TAC-03 Cuts and movement primitives | P3 |  | 95 % | 1,793 | 6.56 | 123.7 | 61.8 | 24.7 | 12.4 | R-ST-01: the first check of the cut and relocation detectors on film; the cuts and kinematics families of the movement grammar (baseline 2) |
| 25 | GS-TAC-09 Transition phases, numbers and roles | P2 |  | 95 % | 312 | 4.19 | 129.5 | 64.8 | 25.9 | 13.0 | R-TR-08, R-TR-09: the transition window and class on film; the transition family of the movement grammar (baseline 2) |
| 26 | GS-TAC-07 Matchups, help, switches and closeouts | P4 |  | 95 % | 873 | 3.83 | 134.2 | 67.1 | 26.8 | 13.4 | R-DF-01: the matchup model against film, the base of every defensive credit; the defense family of the movement grammar (baseline 2): matchup, closeout, help ladder |
| 27 | GS-TAC-06 Post touches, seals and post defense | P3 |  | 95 % | 88 | 0.86 | 135.8 | 67.9 | 27.2 | 13.6 | R-ST-40: post touch and seal as two labels; R-DF-07b, R-DF-29: post defense, doubles and lob help |
| 28 | GS-TAC-10 Sets, alignments and systems | P3 |  | 95 % | 269 | 2.76 | 139.6 | 69.8 | 27.9 | 14.0 | R-ST-05: the set matcher against film; the composition family of the movement grammar (baseline 2) |
| 29 | GS-TAC-11 How a chance starts (advance, first pass, first action, matchups) | P3 |  | 95 % | 184 | 2.70 | 143.3 | 71.7 | 28.7 | 14.3 | the twelve possession-start rows of P3, which name no sample of their own; R-MX-02: why a mismatch arose, the input of the mismatch value rows |
| 30 | GS-TAC-05 Footwork, contests, rebounds and hustle | P2 |  | 95 % | 532 | 3.09 | 147.2 | 73.6 | 29.4 | 14.7 | R-EV-19: the contest fields the shot-quality model reads; R-DT-21, R-DT-22: footwork from pose, the first check on film |
| 31 | GS-TAC-13 Rated decisions and doubled timing marks | P5 |  | 95 % | 385 | 2.38 | 150.3 | 75.1 | 30.1 | 15.0 | R-CO-01, R-CO-02: latency rows that can be gated at all; R-VL-05: the first check of the decision-quality sign |
| 32 | GS-TAC-14 Coach reactions, conduct gestures, bench counts | P5 |  | 95 % | 265 | 0.98 | 151.6 | 75.8 | 30.3 | 15.2 | R-CC-04, R-CC-11: the coach and conduct rows of P5; nothing a gate or a baseline waits for: this set is last |
| 33 | GS-VIS-06 Appearance card items | P1 | dropped | - | - | - | - | - | - | - | dropped by the owner on 3 Dec 2026; the record is kept until its row is removed |

### The build: layers, milestones, tiers and the build rule

Every layer L0 to L8 names the sets that hold its hand truth, the part of each that the scoreboard number reads, and what needs no label. A truth that the build asks and no requirement row names is listed with row_pending and the follow-up that asks the keeper for the row; its test names the layer instead of a row (build_layer). The lint holds every set id, every part and the order of the first two milestones. A set that a milestone needs but whose place in the order the owner has decided otherwise is listed under pending with the open question that asks him again; it keeps the order he gave it, and the lint lets the entry stand only while that question is open.

**Layers.**

| Layer | Gives | Scoreboard number | Hand truth (set: parts) | Needs no label | Row still to write |
|---|---|---|---|---|---|
| L0 | which frames are live main-camera play | live-play recall and precision | GS-VIS-11: main camera frames, other frames, replay segments | the scorebug clock running (clock maps of 33 games) |  |
| L1 | pixel to court metres for every frame | reprojection error of court lines, metres | GS-VIS-09: landmark points, foot points | court geometry of the named-spots pack |  |
| L2 | players, referees, ball, rim | recall and precision per class | GS-VIS-01: designated team boxes, other team ground points; GS-VIS-03: referee boxes; GS-VIS-07: visible ball frames, frames without visible ball; GS-VIS-09: rim marks; GS-VIS-02: slice sample | ten players on the court (play-by-play lineups) | the rim as a detection class has no requirement row (FU-32) |
| L3 | one track per person through contact | track purity and breaks per minute | GS-VIS-10: track clips, line crossings; GS-VIS-04: dense truth | identity anchors once L4 exists |  |
| L4 | a name on a track, or openly unknown | wrong locked labels (target 0) and coverage | GS-VIS-05: read rate windows; GS-STA-08: sub windows; GS-VIS-04: dense truth, slice sample | jersey reads against the roster; play-by-play lineups |  |
| L5 | ball position and holder | holder agreement with play-by-play events | GS-VIS-07: visible ball frames; GS-VIS-08: touches, shots | shots, rebounds and turnovers of the play-by-play |  |
| L6 | pose and body measures in metres | repeatability of each measure across games | GS-VIS-08: jump shot key moments, release body points; GS-VIS-02: facing arrows | repeatability itself needs no label: the same player in different games, which needs locked identity (L4) and the action cut right (L7). The six identity games are the first games it can be read on; results/gold_test/sampler.json counts the MSU shooters with 10, 20 and 30 jump shots on them | the key moments of a jump shot and the pose points at the release have no requirement row (FU-33) |
| L7 | screens, cuts, shots, turnovers | agreement with the owner's labels and the play-by-play | GS-TAC-01: core census, gold v0; GS-TAC-02: ball screens; GS-TAC-03: focal events; GS-TAC-04: jumpers, finishes | play-by-play counts |  |
| L8 | game state, possession value, win probability | calibration against outcomes and markets | GS-STA-01: visible instants; GS-STA-03: field goal makes; GS-STA-04: possession intervals; GS-STA-05: whistles | results and market prices; no hand label is asked for value or win probability |  |

**Milestones.**

| Milestone | Exit test | Sets that hold its truth |
|---|---|---|
| M0 | one two-minute live segment: players detected and tracked, court registered, overlay and numbers, speed measured | GS-VIS-09, GS-VIS-01, GS-VIS-10. Waits for the owner (OQ-GL-23): GS-VIS-11. The sampled instants of the shot-type set are the hand-checked sample of L0 (which frames are live main-camera play). The owner put the set at order 17, outside the minimum schedule (OQ-GL-12, 3 Dec). It stays there until he answers OQ-GL-23; until then L0 is read on what needs no label (the scorebug clock running) |
| M1 | tracked shooter within 1.5 m of the play-by-play shot location on at least 80 % of located shots in two games | GS-TAC-12 |
| M2 | zero wrong locked labels on a hand-checked sample; coverage reported | GS-VIS-05, GS-STA-08, GS-VIS-03, GS-VIS-04 |
| M3 | a full game end to end; state agrees with play-by-play | GS-STA-01, GS-STA-03, GS-STA-02, GS-STA-04, GS-STA-05 |
| M4 | three body measures pass the repeatability gate | no hand label |
| M5 | possession value and win probability calibrated | no hand label |
| M6 | the jump shot: heat map and one explanation in body units | GS-VIS-08 |

**The build rule against the within-gold rule.** docs/build/MISSION.md, the finish line of 4 Dec 2026: a parameter is accepted only when the lower end of its 95 % interval meets the target (for a "never wrong" parameter: the upper end of the bound on the error rate is under the limit), computed with games as the sampling unit, on games that were never used to choose a model, a threshold or a feature. Three differences from the within-gold rule. (1) The unit: games, so k games cannot give more than k / icc_game effective labels. (2) The threshold: the target itself, with no tolerance, so a system exactly at its target passes in 5 % of runs and only a system above it can be accepted. (3) The games: held out by game, where gold-v1 reads three fixed core games. strict = the fewest effective labels with which a system that makes no error at all meets the target as a lower bound (power.n_zero_failures), and the games that many effective labels need (power.games_needed). policy = the effective labels of the within-gold plan (target minus tolerance, power 0.8) and the games they would need as a statement across games. Both are computed by power.acceptance_rows from the target and tolerance of every gate part (gllib.build_rule_table) and printed on the plan page.

| Target | Tolerance of this pack | Effective labels, no error at all | Games for that | Effective labels at the policy | Games for that |
|---|---|---|---|---|---|
| 0.95 | 0.05 | 59 | 4 | 188 | 12 |
| 0.99 | 0.01 | 299 | 18 | 1,018 | 62 |
| 0.995 | 0.005 | 598 | 36 | 2,040 | 123 |

No gate set of gold-v1 as sized can accept a layer under the build rule. Three core games give at most 50 effective labels across games at icc_game 0.06; a 0.95 target needs 4 games for a perfect system and 12 at the policy, a 0.99 target 18 and 62, a 0.995 target 36 and 123. Every G1 to G8 pass of this plan is a statement about the gold games at the target minus the tolerance, and is printed with the words "within gold". The build-rule verdict is printed beside it as "not shown", with the games it needs. What a games-as-unit gold would cost is open question OQ-GL-20.

**Two accuracy tiers.**

- **99 % tier (must be right).** countable or rule-defined: score, game clock, period, fouls, timeouts, possession, who is on the court, a locked identity, made or missed, shot value. Accepted when the lower end of the 95 % interval is at or above 99 % on held-out games, games as the sampling unit. That needs 299 effective labels with no error at all, which at icc_game 0.06 is at least 18 games; at this pack's policy (bound at 98 %, power 0.8) 1,018 effective labels, 62 games.
- **95 % tier (hard).** read from pixels with judgement: positions, pose, action and shot-type labels, coverage. 95 % is the floor: 59 effective labels with no error, at least 4 games at icc_game 0.06; at the policy (bound at 90 %) 188 effective labels, 12 games. For a judgement label (icc 0.21) it is 13 games and 40.
- games = the gold games the largest part of the set lies on: the number of distinct game codes of the row of the set with the most items in results/gold_test/sampler.json (rows that are pieces of one record part count as one; a row that rides on the items of another set takes the games of those items). The lint recomputes it (gllib.index_games). It is not the widest part: a single-item part (the basket attacked on 15 games, the opening tip and the kit labels on 16) or the label-free turnover recall on 15 games does not raise it. judgement: true = the set uses icc_game_judgement. gllib.build_rule_table computes, per set, what its tier needs and whether its games can show it; the table is in results/gold_test/budget.json (build_rule) and on the plan page. No set of gold-v1 has the games its tier needs at the policy; one, the shot-type set, has the games for a perfect system only (pack 0.1.1 said four; its own table showed one).

**Per set: the tier it serves and what that tier needs** (`results/gold_test/budget.json`, build_rule).

| Order | Set | Tier | Gold games | icc between games | Most effective labels those games give | Games for a system with no error | Games at the policy | Build-rule verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | GS-VIS-09 Floor points and court mapping error | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 2 | GS-VIS-01 Person boxes and non-player exclusion | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 3 | GS-VIS-10 Track clips for tracking scores | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 4 | GS-TAC-12 Named-spot checks on film | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 5 | GS-TAC-01 Turnovers (gold v0 into v1) | 95 % | 3 | 0.21 | 14.3 | 13 | 40 | not shown |
| 6 | GS-VIS-05 Jersey numbers and the readable share | 99 % | 4 | 0.06 | 66.7 | 18 | 62 | not shown |
| 7 | GS-STA-08 Substitution times and lineups from video | 99 % | 7 | 0.06 | 116.7 | 18 | 62 | not shown |
| 8 | GS-VIS-02 Orientation slices and torso facing | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 9 | GS-VIS-03 Team labels by jersey pairing | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 10 | GS-VIS-04 Identity player-frames | 99 % | 6 | 0.06 | 100 | 18 | 62 | not shown |
| 11 | GS-VIS-07 Ball on sampled frames | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 12 | GS-VIS-08 Ball event times, touches and rim contact | 95 % | 3 | 0.06 | 50 | 4 | 12 | not shown |
| 13 | GS-STA-01 Game clock and scorebug | 99 % | 12 | 0.06 | 200 | 18 | 62 | not shown |
| 14 | GS-STA-03 Make frames | 99 % | 4 | 0.06 | 66.7 | 18 | 62 | not shown |
| 15 | GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | 99 % | 3 | 0.06 | 50 | 18 | 62 | not shown |
| 16 | GS-STA-04 Ball-control state, possessions and frontcourt status | 99 % | 3 | 0.06 | 50 | 18 | 62 | not shown |
| 17 | GS-VIS-11 Camera shot type, replays and stat graphics | 95 % | 6 | 0.06 | 100 | 4 | 12 | a perfect system can be shown |
| 18 | GS-STA-05 Whistles, call latency and audio events | 99 % | 3 | 0.06 | 50 | 18 | 62 | not shown |
| 19 | GS-TAC-02 Screens (atomic tags) | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 20 | GS-TAC-08 Scheme state per possession (the possession census) | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 21 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | 99 % | 6 | 0.06 | 100 | 18 | 62 | not shown |
| 22 | GS-STA-06 Officials, signals and calls | 95 % | 7 | 0.21 | 33.3 | 13 | 40 | not shown |
| 23 | GS-TAC-04 Ball actions (passes, drives, shots, dribble moves) | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 24 | GS-TAC-03 Cuts and movement primitives | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 25 | GS-TAC-09 Transition phases, numbers and roles | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 26 | GS-TAC-07 Matchups, help, switches and closeouts | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 27 | GS-TAC-06 Post touches, seals and post defense | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 28 | GS-TAC-10 Sets, alignments and systems | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 29 | GS-TAC-11 How a chance starts (advance, first pass, first action, matchups) | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 30 | GS-TAC-05 Footwork, contests, rebounds and hustle | 95 % | 5 | 0.21 | 23.8 | 13 | 40 | not shown |
| 31 | GS-TAC-13 Rated decisions and doubled timing marks | 95 % | 3 | 0.21 | 14.3 | 13 | 40 | not shown |
| 32 | GS-TAC-14 Coach reactions, conduct gestures, bench counts | 95 % | 6 | 0.21 | 28.6 | 13 | 40 | not shown |
| 33 | GS-VIS-06 Appearance card items | - | - | - | - | - | - | dropped |

**Play-by-play as truth.** Play-by-play is truth for what it is the record of (the score, fouls charged, who is credited, the shot value). It costs no label. A check against it needs the system's output, so it runs on a game only when that game has video: the count that limits it is the held-out games with video, not the games of play-by-play.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `games_held` | 2,700 | games | games of play-by-play held privately; the figure is a floor | decision: the lead's note of 4 Dec 2026; counted in the private store, not by this pack |
| `with_video_held_out` | 17 | games | coded gold games; 16 have a play-by-play the sampler has read and the hold game is read once per release candidate. G37 is a second recording of one of the 17 and adds no game | measured: results/gold_test/sampler.json games |

- Recall of live-ball turnovers (GS-TAC-01): read on the 164 play-by-play turnover rows with a steal of the fifteen coded games with a play-by-play, not on gold v0. No owner time. 132 are needed.
- The shot-spot check (GS-TAC-12): its 86 rows are opened straight from the play-by-play of the five tactics games (477 located shot rows, 204 three-point tries), not through a later set. 0.29 h, order 4.
- The rows that need no hand label (traceability.no_hand_label_rows: scores, fouls, lineups against the box score) are read on every held-out game with video and on every holdout game of the development pool, with games as the unit. On the play-by-play alone (the state fold: score, fouls, possession arrow from the rows) they run on all 2,700 games: at icc_game 0.06 that is far above the 62 games the 99 % tier needs at the policy.
- Base rates that sized sets from 11 or 33 games (turnover rows per game, the live share, offensive fouls, free-throw trips, substitution rows) can now be counted on 2,700 games. They change no label count of 0.1.1; they replace the assumed rates when a set is re-sized (TD-04).

More play-by-play does not make any hand-labelled set larger: a label needs film, and the pool has 38 recordings of 37 games. Recall of events on film, positions, identity and timing stay limited by the gold games.

**New recordings.** Decided on 11 Dec 2026: one each (OQ-GL-21, "yes to all recommended"; the lead assigned which). G37, a 59.94 fps recording of a Michigan State home game, is held out (role frame_rate_tier). It shows the game that is G05. It is held for the sets where one frame matters (stepped time marks, jersey windows, dense identity), because docs/build/MISSION.md proves each layer on the best footage first. No label set draws from it yet and no labelling hour is added: the 59.94 sets are sized in a later version (to-do TD-15). G38, a 59.94 fps recording of a game of two other teams, is a training game of the development pool: what the build wants to learn about 59.94 fps against 30 is developed on it and on the other training games, never on G37.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `new_recordings` | 2 | recordings | full games at a true 59.94 frames a second, in the pool since 11 Dec 2026 as G37 and G38; the first recordings at the frame rate the identity pack asks | measured: header reads of 11 Dec 2026, private list of recordings added after the draw (1280x720 and 1920x1080, both 60000/1001 frames a second); the sampler reads that list |

## 2. The games

The recordings gold-v1 may draw from, as counts. Game keys, dates and the code -> game mapping stay in the private folder.

**Roles.**

| Role | Games | Codes | What it is for |
|---|---|---|---|
| core | 3 | G01, G02, G03 | every possession labelled for events, control state and whistles; every vision set draws from them |
| hold | 1 | G04 | the unseen game: another arena and another source (R-GT-01). Labelled last; its labels are sealed; the system reads it once per release candidate |
| extra | 3 | G05, G06, G07 | games that take part in the sets that need more than three games. Six games (G01-G03, G05-G07): identity, shot type, substitutions, bench. Five games (G01-G03, G05, G06): twelve of the fourteen tactics sets. G05 is the game that carries the owner's 50 screen tags; G06 is a 2026-27 home game, so that three of the five tactics games are home games (R-DQ-17) |
| light | 9 | G08, G09, G10, G11, G12, G13, G14, G15, G16 | games that serve the clock set only: their 1 fps clock maps are the pre-labels. The clock set takes one instant per clock run, about 200 per game, so it needs twelve games (GS-STA-01). They are held-out games like every other coded game and are in the register |
| source_tier | 1 | G17 | the tournament replay that is not the hold game: the 1080p source of R-GT-03. It carries the frame-exact timing labels beside the core games (make frames, score lag, whistles), the substitution windows and the 1080p jersey windows (OQ-GL-4). Its code is the last one so that the earlier codes keep their meaning |
| interim | 7 | G18, G19, G20, G21, G22, G23, G24 | the recordings that hold items of the frozen gold v0 (R-VA-17; 202 turnover items on 11 games, 10 of 2025-26 and the exhibition) and got no role above. Four of the 11 games have a role of gold-v1 (G05 extra; G11, G13 and G15 light); the other seven are these. They are held-out games like every coded game and are in the register: no clip of them trains, tunes or chooses anything. No part of gold-v1 draws from them; their only gold is the turnover items they already hold (GS-TAC-01 part gold_v0). The first split of 4 Dec had filed these seven as development games (two as holdout, five as training); the independent check of pack 0.1.1 found it |
| development | 13 | G25, G26, G27, G28, G29, G30, G31, G32, G33, G34, G35, G36, G38 | the development pool of docs/build/ARCHITECTURE.md section 4.1: every recording that got no role above. Split once, by game, by the seeded draw: 5 holdout games (G25 to G29: three home, one away and one neutral game, three venues) on which bake-off pass marks are judged, and 7 training games (G30 to G36: three home and four away games) for training and tuning. Five, because the largest bake-off of the architecture page asks clips from 5 holdout games, and seven are left, because its largest training need is 6 games. The pool holds one neutral game and it is a holdout game. They carry no gold item of any set or version, not even a single one (split_rules.development). Since 11 Dec 2026 there is an eighth training game: G38, a 59.94 fps recording of a game of two other teams, added after the draw by the owner's answer to OQ-GL-21. It took part in no draw, so the 12 drawn games keep their split and their codes. A recording captured later joins the training games until the owner gives it a role |
| frame_rate_tier | 1 | G37 | a 59.94 fps recording of a Michigan State home game, added after the draw and held out by the owner's answer to OQ-GL-21 (11 Dec 2026). It shows the game that is G05, from another source: a second recording, not a new game, so the register holds 25 recordings of 24 games. G05 is held out, so this recording had to be: a clip of the game is a leak whichever recording it is cut from, and a comparison of the two recordings is a read of a held-out game. Its role in gold: held for the sets where one frame matters (stepped time marks, jersey windows, dense identity; one frame is 17 ms instead of 33). No label set draws from it yet and no hour is added to either schedule: which frame-critical parts of the G05 game are labelled on it is sized in a later version (to-do TD-15). It is 1280x720: it meets the frame rate of the identity pack's recording standard, not its resolution. What holdout_log HL-01 says of G05 holds for it too (HL-03). No clock map and no possession cut yet |

**The draw, by code** (`results/gold_test/sampler.json`; the code to game mapping is private).

| Code | Role | Clock map | Clock availability | Note |
|---|---|---|---|---|
| G01 | core | yes | 0.70 or more |  |
| G02 | core | yes | 0.70 or more |  |
| G03 | core | yes | 0.70 or more |  |
| G04 | hold | no | not measured |  |
| G05 | extra | yes | 0.70 or more |  |
| G06 | extra | yes | 0.70 or more |  |
| G07 | extra | yes | 0.70 or more |  |
| G08 | light | yes | below 0.70 |  |
| G09 | light | yes | below 0.70 |  |
| G10 | light | yes | 0.70 or more |  |
| G11 | light | yes | 0.70 or more |  |
| G12 | light | yes | 0.70 or more |  |
| G13 | light | yes | 0.70 or more |  |
| G14 | light | yes | 0.70 or more |  |
| G15 | light | yes | 0.70 or more |  |
| G16 | light | yes | 0.70 or more |  |
| G17 | source_tier | no | not measured |  |
| G18 | interim | yes | 0.70 or more |  |
| G19 | interim | no | not measured |  |
| G20 | interim | yes | 0.70 or more |  |
| G21 | interim | yes | 0.70 or more |  |
| G22 | interim | yes | below 0.70 |  |
| G23 | interim | yes | 0.70 or more |  |
| G24 | interim | yes | 0.70 or more |  |
| G25 | development | yes | 0.70 or more |  |
| G26 | development | yes | 0.70 or more |  |
| G27 | development | yes | 0.70 or more |  |
| G28 | development | yes | 0.70 or more |  |
| G29 | development | yes | 0.70 or more |  |
| G30 | development | yes | 0.70 or more |  |
| G31 | development | yes | 0.70 or more |  |
| G32 | development | yes | 0.70 or more |  |
| G33 | development | yes | 0.70 or more |  |
| G34 | development | yes | 0.70 or more |  |
| G35 | development | yes | below 0.70 |  |
| G36 | development | yes | 0.70 or more |  |
| G37 | frame_rate_tier | no | not measured | added after the draw; a second recording of the game G05 |
| G38 | development | no | not measured | added after the draw; training game |

**Why these games: the selection rule.** The rule the sampler applies. Same pool file and same seed give the same games. The `seed` is 20261202 (seed of every draw of this pack).

1. Frame: recordings with a play-by-play possession cut and a passed intake report. The exhibition is out (no possessions cut).
2. Core (3): one home, one away and one neutral game from the B1G+ 2025-26 group; three different venues; three different scorebug layouts (Fox, FS1 and FS2 count as one layout family; BTN, NBC and Peacock, CBS, ESPN and the conference stream as one each - assumed until the kit labels are made, when the layout is keyed too); three different jersey pairings; one game from each third of the season by game order. No core game has a clock availability below 0.70. The game that carries the owner's screen tags is set aside for G05 before this draw. Among the triples that meet all of this, the seeded draw picks one. If no triple meets all of it, the conditions are dropped in this order until one does: season third, network, jersey pairing.
3. Hold (1): one of the two tournament replays, by the seeded draw: another arena, another source, another scorebug (R-GT-01). The other replay becomes the source-tier game of R-GT-03 and takes the timing labels the rows ask for on "game 1" (OQ-GL-4).
4. Extra (3), in this order: G05 is the game that already carries the owner's screen tags (its 50 tags are kept); G06 is a 2026-27 game by the seeded draw among those with a possession cut (both are home games, which gives the three home games R-DQ-17 asks among the five tactics games); G07 is drawn from the rest of the 2025-26 group, preferring a venue and a layout not yet used.
5. Light (9): from the games with clock maps: two of the four low-availability games, then seven by the seeded draw, each time from the layout family with the fewest games so far, so that every layout of the pool is among the twelve clock games.
6. Source tier (1): the tournament replay that the hold draw did not pick (G17).
7. Interim (7): every recording that holds an item of the frozen gold v0 and got no role above, in the seeded order (G18 to G24). The sampler reads the game list of the private gold v0 file; a game of that file that is missing from the pool file stops the build.
8. Development (12): every recording that got no role above. In the seeded order of those recordings the holdout games are the first home, the first away and the first neutral game, then games of a venue not yet among them until three venues are in, then the order as it comes, until there are 5 (G25 to G29). The other 7 are the training games (G30 to G36). No part of any set draws from a development game.
9. Added after the draw (2, since pack 0.1.2): a recording that joins the pool after the draw takes part in no seeded step, so no earlier role and no earlier code moves. The owner gives it its role. The sampler reads the role from the private list of added recordings and codes the recording after the last code, in the order of that list: G37 is held out (frame_rate_tier) and G38 is a training game of the development pool (OQ-GL-21, 11 Dec 2026). A second recording of a game is held out exactly when the game is: the sampler refuses a list in which a recording of a held-out game or of a holdout game of the development pool is a training game, or in which a recording of a development game is held out.
10. Held out: the 24 games with a role of gold: the 17 coded games of gold-v1 and the 7 interim games of gold v0, in every recording of them. Since 0.1.2 one of the 24 has a second recording, G37, so the register holds 25 recordings. Pack 0.1.0 also took single gold items (kit colours, the basket attacked, the opening tip) from the 19 recordings without a code, which made every possible development game a gold game too. Since 0.1.1 those three parts draw from the coded games only.
11. A game that a build stream has already used to choose a model, a threshold or a feature cannot be a gold game for that layer. If such a game is found among the coded ones it is logged (versioning.holdout_log) and the owner decides: the choice is made again on a development game, or the game is replaced by the next of its draw.
12. The list (codes, private keys, strata, seed, hash) is registered before labelling starts (R-VA-16). A game that fails intake later is replaced by the next game of the same draw, and the replacement is logged.

**What the draw gave.** The draw of 2 Dec 2026 on the private pool (tools/specgen/gold/sampler.py --build). The list with game keys is private; these are its checks.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `core_triples_meeting_the_rule` | 39 | triples | triples of the frame that meet every condition that can be checked; no condition had to be dropped | measured: results/gold_test/sampler.json games.checks |
| `layouts_in_clock_games` | 6 | layout families | all six layout families of the pool are among the twelve clock games | measured: results/gold_test/sampler.json games.checks |
| `home_games_among_five` | 3 | games | home games among G01-G03, G05, G06 (R-DQ-17 asks three) | measured: results/gold_test/sampler.json games.checks |
| `d19_share_2025_26` | 0.667 | share | held-out games among the 33 games with footage of 2025-26: the 16 coded games of that season and 6 interim games; D19 asks at least 0.20. The share counts games: G37 is a second recording of one of the 16 and changes nothing | measured: results/gold_test/sampler.json games.checks.d19_register |
| `d19_share_2026_27` | 0.5 | share | held-out games among the 4 games with footage of 2026-27: one coded game and the exhibition, an interim game. It was 2 of 3 until the training game G38 joined on 11 Dec 2026 | measured: results/gold_test/sampler.json games.checks.d19_register |
| `recordings_held_out` | 25 | recordings | recordings in the register: the 24 that carry a gold item (the 17 coded games of gold-v1 and the 7 interim games of gold v0, and no other) and G37, the second recording of G05 that the owner holds out. 24 until pack 0.1.1 | measured: results/gold_test/sampler.json games.held_out |
| `games_held_out` | 24 | games | games in the register: G37 shows the game that is G05, so the 25 recordings are 24 games. The owner's answer of 11 Dec 2026 added a recording to the register and no game | measured: results/gold_test/sampler.json games.checks.games_held_out |
| `gold_v0_games` | 11 | games | recordings that hold an item of the frozen gold v0: 4 with a role of gold-v1 and the 7 interim games. All 11 are in the register | measured: results/gold_test/sampler.json games.checks (the game column of the private gold v0 file) |
| `development_holdout_venues` | 3 | venues | the 5 holdout games of the development pool cover three venues and all three sites (3 home, 1 away, 1 neutral), as docs/build/ARCHITECTURE.md section 4.1 asks | measured: results/gold_test/sampler.json games.checks |
| `development_games_with_a_gold_item` | 0 | games | the split by game: no manifest item of any set of gold-v1 and no item of gold v0 lies on a development game. The sampler refuses to build otherwise, and tests/gold/test_sampler.py checks both | measured: results/gold_test/sampler.json measured_counts, split by game |

**The pool.**

| Group | Recordings | Resolution | Frames per second | Sites | Note |
|---|---|---|---|---|---|
| b1g plus 2025 26 | 31 | 1280x720 | 30.0 | home 16, away 10, neutral 5 | replays with breaks shortened |
| b1g plus 2026 27 | 2 | 1280x720 | 30.0 | home 2 | not yet in registry/games.csv |
| exhibition 2026 27 | 1 | 1280x720 | 30.0 | home 1 | no play-by-play possessions cut |
| tournament replays 2025 26 | 2 | 1920x1080 | 29.97 | neutral 2 | another source and another scorebug; the "game 1" and "game 2" of R-MB-04, R-VA-10 and R-SY-02 |
| added 59 94 fps | 2 | 1280x720 (G37) and 1920x1080 (G38) | 59.94 | home 1, no_msu_team 1 | added after the draw, on 11 Dec 2026; another source than the 36; not in registry/games.csv; no clock map and no possession cut yet. G37 is a second recording of the home game that is G05. G38 shows a game of two other teams; its picture looks like an enlarged 720p picture (not measured) |

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `recordings` | 38 | recordings | everything recorded so far: the 36 recordings of the draw and the 2 added on 11 Dec 2026. They show 37 games, because one of the added recordings is a second recording of a game of the draw | measured: private research pool file, header reads of all 36 files (2 Dec 2026), and the private list of recordings added after the draw, header reads of its 2 files (11 Dec 2026) |
| `games_with_clock_maps` | 33 | games | 1 fps clock readings exist as pre-labels | measured: results/live_state_test/measured_sensors.json |
| `clock_availability_median` | 0.82 | share | share of in-period seconds with a kept clock reading | measured: results/live_state_test/measured_sensors.json (range 0.42-0.92) |
| `low_availability_games` | 4 | games | games below 0.70: the unusual layouts and long hidden stretches | measured: results/live_state_test/measured_sensors.json per_game (0.42, 0.58, 0.66, 0.67) |
| `hidden_runs_per_game` | 73 | runs | median number of stretches with the bug hidden | measured: results/live_state_test/measured_sensors.json clock.hidden_runs (length p50 6 s, p90 19 s, p99 110 s) |
| `recording_standard_met` | 0 | recordings | recordings at 1080p and 59.94 fps, the standard the identity pack sets for player-level numbers (ACC-R1). The two recordings added on 11 Dec 2026 meet its frame rate. G37 is 720p. G38 is a 1080p file, but its picture looks like an enlarged 720p picture, so it is not counted until its detail is measured; it is a training game in any case | measured: header reads - 34 files at 720p 30 fps, 2 at 1080p 29.97 fps (OQ-GL-1), 1 at 720p 59.94 fps and 1 file of 1080p at 59.94 fps (11 Dec 2026) |
| `games_with_possession_cut` | 33 | games | games whose play-by-play possessions are cut and placed on the video | measured: results/gold_test/sampler.json pool (sampler run of 2 Dec 2026) |
| `replays_without_state` | 2 | recordings | the two tournament replays have no clock map and no possession cut: the per-game pipeline has not run on them. The hold game and the source-tier game cannot carry video times until it has | measured: results/gold_test/sampler.json waits_for_pipeline_state |
| `added_recordings_without_state` | 2 | recordings | G37 and G38 have no clock map and no possession cut either. No part of gold-v1 draws from them, so nothing waits for it today; the sizing of the 59.94 sets on G37 does (to-do TD-15) | measured: results/gold_test/sampler.json games.per_code (clock_map false for G37 and G38) |

Not recorded anywhere: Jersey pairing (kit colours of both teams) is stored nowhere. It is labelled once per game (about 1 minute, the kit labels of GS-VIS-03). Until then the draw treats the pairing as unknown: the list is drawn, the kit labels are made, and a triple with two equal pairings is replaced by the next triple of the same seeded order before the list is registered.

**Split rules.**

- **Never trained on.** No gold item is in any training, tuning or bake-off manifest (R-HR-07), and no clip of a held-out game is in one. Two tests (ACC-GL-9): an empty intersection of item ids, and at game level tools/specgen/gold/sampler.py --leak-check <manifest>, which names by code every game a manifest touches in three classes: held-out games, coded, interim or the frame-rate tier recording (a leak for any use; a second recording of a game names the code of the game beside its own), holdout games of the development pool (allowed for judging a pass mark, a leak for training or tuning) and training games (free). A bake-off is a model choice: its clip list is a manifest like any other.
- **Decision D19 (held-out register).** Decision D19 asks for a held-out game register of at least 20 % of the games with footage, by game, before any fit (R-VA-11; file registry/holdout_games.csv, which does not exist yet). Rule of this pack since 0.1.1: every recording that carries any gold item of any version is entered in that register before labelling starts. Those are the 17 coded games of gold-v1 (core, hold, source tier, extra and light; 0.1.0 left the nine light games out) and the 7 interim games that hold gold v0: 24 recordings. Since 0.1.2 the register also holds G37, the second recording of the game G05, which the owner holds out (OQ-GL-21): 25 recordings of 24 games, and the D19 share counts games. The register is private (OQ-GL-17); the repo holds its counts (results/gold_test/sampler.json games). Read per layer: this register splits games for everything that is read from video, and the product build (stream E) splits play-by-play games by a hash of the game for the parameters fitted on play-by-play; the game of G05 and G37 is in both registers, and its side in one split neither follows from nor changes its side in the other.
- **Development pool.** Development games carry no gold item of any version: no item of gold-v1 and no item of gold v0. They are the 12 recordings without a role, split once by the seeded draw into 7 training games and 5 holdout games (roles.development; docs/build/ARCHITECTURE.md section 4.1 still names 19, 12 and 7: follow-up FU-37), so the build has games to train on and games to judge pass marks on from its first day. The first split of 4 Dec counted 19, because it looked at the manifests of gold-v1 only; 7 of the 19 hold frozen gold v0 items and are interim games now (roles.interim). Labels made on them follow the same guide and are never called gold. Kit colours, the basket attacked and the opening tip of a development game may be written down as pool metadata; no test of this pack reads them. Since 0.1.2 the pool has a thirteenth development recording, the training game G38 (roles.development): the owner gave it its role, it was in no draw, and it holds no gold item.
- **Seasons.** Games of 2025-26 may enter gold-v1. D19 does not bar them; "2025-26 held out until the end" is a rule for prediction models (R-PR-04). Without 2025-26 only three recordings remain, all home, and the three arenas of the gold-v1 definition could not be met.
- **Tuning.** Several rows and pack journals plan to fit a value "on gold" (gate targets calibrated on the first three labelled games; screens, composition, transition and defense journals). That is tuning, and gold may not be tuned on. Those labels come from the development games, labelled by the same guide, and are reported apart.
- **Hold game.** The hold game is never used to choose a threshold, a model or a label rule. Every run on it is logged (run_records.holdout_touched). No session that builds, tunes or chooses a model sees its frames: its clips are cut by the sampler script, the owner labels them alone, and the session labels nothing on it (quality_control.double_labelling.session_blind_share_hold_game).
- **Single items from other games.** Three parts take one label per game: the basket attacked per half (GS-STA-04), the opening tip (GS-STA-07) and the kit colours (GS-VIS-03). Pack 0.1.0 took them from 30, 35 and 36 recordings, most of them without a role, so every recording that could become a development game already carried gold. Since 0.1.1 they come from the coded gold games only, the hold game left out: 15 games with a clock map (30 halves), 16 opening tips, 16 kit labels. The seven interim games give none: they are held out for the gold v0 items they hold, and nothing new is labelled on them. The bounds the three parts support are looser and each record says so.
- **The review queue.** The disagreement-ranked queue (R-HR-03, R-MM-05) feeds development and training labels. An item it picks enters gold only in a set marked hard_cases, which is reported apart and never as a gate number. The 10 % random share of the queue is drawn by the sampler with a stored probability and may enter gold.

**Waits for the pipeline.** G17 has no clock and no possessions; G04 has no clock and no possessions.

## 3. Principles

| Id | Principle | Rule | Where it is exact | Acceptance |
|---|---|---|---|---|
| P1 | Every test has its labels | Every requirement or acceptance row whose test needs hand labels is served by one label set, which names the statistic it computes for that row. A set that no row reads is cut. A row that film labels cannot serve is listed under out_of_scope with the reason. | traceability: 237 label-needing rows of the research inventory -> 33 sets (one of them, GS-VIS-06, dropped by the owner on 3 Dec 2026 and kept as a record until its row is removed), 9 merged rows carried by their parent, 4 rows out of scope, 3 rows served in part (traceability.partly_served). 0 rows without a place, 0 sets without a row. Truth that the build asks and no requirement row names yet (the rim in the image, the key moments of a jump shot) is listed under build.layers with the follow-up that asks for the row. budget.passes: every work item of every set lies in exactly one pass. | ACC-GL-2, ACC-GL-7 |
| P2 | Sample sizes come from statistics | Every n is the result of a power.py call stored beside it: the target, the decision rule, the interval method, the cluster unit, the intra-cluster correlation with its source, the design effect and the effective n. A round number in a requirement is examined (what it can and cannot show) before it is kept or replaced. | statistics.decision_rules and statistics.params; a set states n.parts[].basis and the lint reproduces every one within 1 label. | ACC-GL-3 |
| P3 | Sampling covers the hard cases and stays a probability sample | Strata come from the requirements (orientation slices, jersey pairings, arenas, layouts, shot types, clock situations, crossings, substitution windows, last minute, transition, zones) and from measured data (scorebug availability, hidden stretches). Manifests are seeded and reproducible. Every item stores its inclusion probability, so an oversampled stratum is weighted back. Items picked by model disagreement never enter a gate number. | game_pool.selection_rule, each set's strata and sampling; tools/specgen/gold/sampler.py writes the manifests (private) and results/gold_test/sampler.json: targets against filled per stratum and the hashes. | ACC-GL-4 |
| P4 | The owner's time is budgeted in seconds | Each set states the seconds per item, measured from his own sessions where they exist and estimated with a basis elsewhere, the pre-labelling that is allowed and the pre-labelling that is not, and its hours. Two schedules are given. The order puts first the labels that open the most gates per hour. | hours = sum over the work items of items x seconds / 3600; budget.passes, budget.schedules (minimum and full, at 2, 5 and 10 h a week), budget.cut_list; set_index order. | ACC-GL-10 |
| P5 | Label quality is measured, not assumed | Blind re-show, agreement statistics per label type, adjudication and consistency checks are part of the plan and of the budget. A gold set with e % wrong labels cannot certify a target above 100 - e %. | quality_control: re-show max(5 %, 60 items) per label type, agreement thresholds, 12 consistency checks, the fate of a failed label. | ACC-GL-6, ACC-GL-8 |
| P6 | Frozen means versioned | Gold-v1 is frozen once labelled and checked. A fix makes gold-v1.1 with a changelog. Nothing in gold is ever trained on or tuned on, and no clip of a held-out game is used to choose a model. The hold game stays unseen by the system and by every session that builds or tunes it. Gold v0 enters v1 only after the owner has labelled every session-resolved item blind. | versioning: states, manifest hash, changelog fields, the never-trained-on test at item and at game level (sampler.py --leak-check), the error audit, the hold-out log, the gold v0 path. | ACC-GL-9 |
| P7 | Better truth replaces hand labels where it exists | An official record replaces hand labels for the quantity it is the record of (score, fouls charged, who is credited). Any other source replaces labels only after its error, measured against hand labels, is below one third of the error the test allows; until then it checks labels. | truth_sources: one row per source with replaces / checks / never. | ACC-GL-2 |

## 4. Statistics in plain words

A test on labels gives a share, for example 96 % of boxes found. The true share of the system is not known; the labels only bound it. Four ideas carry every number of this plan.

- **Lower bound.** From the labels we compute the share the system reaches at least, with 95 % confidence. More labels pull this bound closer to the observed share.
- **Tolerance.** A gate passes when the lower bound is at or above the target minus a stated tolerance. Without a tolerance a system that is exactly as good as the target would fail almost every time, because a bound always sits below the observed share.
- **Clusters.** Labels that share a cause of error are not independent: ten players in one frame, two screens of one possession, every frame of one clip. Such labels count for less than their number. The design effect says by how much, and labels divided by the design effect is the effective n. Every sample size here is an effective n first and a label count second.
- **Zero is a bound too.** "0 swaps" means little without the exposure it was seen on. Zero events in an exposure of E bound the rate at 3.0 / E.

**Two levels of statement.**

- **within gold.** The gate decision of gold-v1. The gold games are a fixed benchmark ("G1 to G8 each pass on gold-v1"). Games are strata, not clusters. Clusters are the units inside a game that share errors: clip, possession, clock run, track. The bound is a statement about the main-camera live play of the gold games, at the target minus a tolerance. It is not the acceptance rule of the build (build_rule below). Used for: every pass or fail in this pack.
- **across games.** The statement about games nobody labelled. Games are the clusters; the interval comes from resampling whole games (R-VA-06). With k games the effective n cannot exceed k / icc_game however many labels each game gets. Used for: reported beside every gate number, never a gate in gold-v1: three core games give at most 50 effective labels at icc_game 0.06 (14 at the 0.21 measured for a judgement label). The unseen hold game is the check that a pass carries over..

**Decision rules.** Every test of every set names one of these.

| Rule | How a pass is read |
|---|---|
| `share_gate` | A share target p0 (recall, precision, accuracy, share within a tolerance) passes when the one-sided 95 % Wilson lower bound of the effective counts is at or above p0 - tolerance. The point estimate is reported beside it. |
| `zero_gate` | Only for a row that literally says 0, never or 100 % (the test names the words: row_is_literal_zero). It passes only with 0 failures and is reported as 0 of n with the exact bound 1 - 0.05^(1/n_eff); n is chosen so that the bound is the share the row can live with. A row that names a share below 1 (99 % recall) is a share_gate: read as a zero rule, a system exactly at 99 % would pass 0 of 299 in 5 % of runs. One exception: a zero rule on such a row that the owner accepted by a question stays until he changes it. The test then names that answered question (owner_decision) in place of the words, and the open question that offers the share reading is named in its result_reads. On 4 Dec 2026 that is the replay recall of GS-VIS-11 (OQ-V5; the share reading is OQ-V7). |
| `zero_event_rate` | A "0 events" row (identity swaps) passes only with 0 events. It is reported with its exposure and the upper bound 3.0 / exposure (exact Poisson, one-sided 95 %). The exposure is counted, not planned: only the minutes that carry truth (main-camera frames that are not excluded) count, and the measured figure is printed beside the bound. |
| `percentile_gate` | A median or p90 limit L is tested as a share: share(error <= L) >= 0.50 or >= 0.90, by share_gate. The percentile itself is reported with a cluster bootstrap interval. |
| `paired_gain` | An ablation row (A beats B by d points) is a paired test on the same labels (McNemar). The row is only called shown when the pairs reach power.n_paired_difference for d. |
| `mean_score` | A score that is a mean over clips (HOTA, IDF1) is reported with a bootstrap interval over clips inside the gold games, and over games beside it. It passes when the lower end of the clip interval is at or above the target minus the tolerance of its tier. |
| `reported` | A number with no gate (coverage, time to restore) is sized by the half-width wanted and reported with its interval. |
| `f1_pair` | A row that asks an F1 of t is read as two shares, recall and precision, each tested by share_gate against t. Both passing implies F1 at or above t. F1 itself is printed with a cluster bootstrap interval and is never the gate, because it is not a share and has no exact interval. Records written before this rule cite share_gate for the two shares; the reading is the same. |

**Interval methods.**

| Method | Use |
|---|---|
| `wilson` | Wilson score interval on effective counts (x / deff, n / deff). Default for every share. |
| `exact` | Clopper-Pearson, for zero-failure rows and for any n_eff below 40. |
| `poisson` | Exact Poisson bound for event rates per exposure. |
| `cluster_bootstrap` | 2,000 resamples of whole clusters (clips inside games; whole games beside it), percentile interval. |

**Parameters.**

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `conf` | 0.95 | share | confidence of every one-sided bound and every interval | definition: the usual level; R-ID-01 and identity_pack:ACC-1 already state their zero at one-sided 95 % |
| `power` | 0.8 | share | chance that a system whose true share equals the target passes its gate | assumed: the usual planning value; at power 0.5 a system that meets the target fails every second run |
| `tolerance_gate_cap` | 0.05 | share | gate rows (G1-G8): tolerance = min(1 - target, this cap). The lower bound must exclude an error rate twice the allowed one, and never sits more than 5 points below the target | calc: power.py table - 0.995 -> threshold 0.99, n_eff 2,040; 0.99 -> 0.98, 1,018; 0.97 -> 0.94, 337; 0.95 -> 0.90, 188; 0.90 -> 0.85, 294. With tolerance 0 a system exactly at its target passes in 5 % of runs (power.shows) |
| `tolerance_class` | 0.1 | share | rows outside the gates that score one class or one attribute (P2-P5): the lower bound may sit 10 points below the target | calc: plan(0.80, 0.10) needs 125 effective labels, plan(0.85, 0.10) 106, plan(0.75, 0.10) 135 - the range of the 100-300 the rows name. A tolerance of 0.05 would need 453 per class at a 0.80 target (n_for_lower_bound(0.80, 0.05)), more than any row names and more than the owner can label per class |
| `icc_same_clip` | 0.5 | correlation | two frame labels of one clip of at most 10 s (same players, same camera pose, same lighting) | assumed: no published value exists (research C.2); adjacent frames are near copies, frames some seconds apart are not. Replaced by the value measured on the first labelled batch (OQ-GL-9) |
| `icc_same_frame` | 0.2 | correlation | two player labels of one frame (shared image quality and camera distance, different bodies) | assumed: below icc_same_clip because the players differ; replaced on the first batch (OQ-GL-9) |
| `icc_same_possession` | 0.2 | correlation | two event or tag labels of one possession (shared tracking quality, shared defence) | assumed: replaced on the first batch (OQ-GL-9) |
| `icc_same_clock_run` | 0.5 | correlation | two clock instants of one run between a start and a stop: an offset error lasts for the whole run | assumed: one instant per run is sampled, so the value only matters if a run is sampled twice |
| `icc_game` | 0.06 | correlation | two labels of one game but different clips, for labels that read a sensor (clock, scorebug, detection). Used for the across-games statement and for the build rule | measured: results/live_state_test/measured_sensors.json - clock visible per second between 33 games 0.059, rounded up. These are sensor properties, not model errors (none exist yet); replaced by the first model run |
| `icc_game_judgement` | 0.21 | correlation | the same for labels that are a judgement (turnover kinds, tactics classes): the across-games statement of such a set uses this value | measured: private gold v0 - "not a clean turnover" between 11 games 0.21. One label type on 202 items; replaced per label type when its agreement sample exists |
| `icc_game_low` | 0.03 | correlation | the low end of the measured values; every across-games figure is printed at this value and at icc_game_judgement beside the one it uses | measured: private gold v0 - live share among turnovers between 11 games 0.03 |
| `min_gap_same_track_s` | 5 | s | two sampled frames of one player are at least this far apart, so that the frame sample is not a set of near copies | assumed: a possession lasts about 18 s and a player changes pose and place within 5 s; checked when icc_same_clip is measured |
| `label_error_share_of_allowed` | 0.333 | share | the label error of a set must stay below this share of the error its strictest gate allows (0.17 % for a 99.5 % gate), or the gate certifies the labels and not the system | published: Northcutt et al. 2021 - at least 3.3 % label errors on average in ten public test sets, enough to flip model rankings (research C.7). One third is assumed |
| `min_games_across` | 9 | games | below this many games the across-games interval is reported as "not informative" instead of as a number. It follows from icc_game: the lint recomputes it | calc: power.games_needed(135, icc_game 0.06) = 9: the fewest games whose ceiling reaches the 135 effective labels the largest class-tier plan needs (plan(0.75, 0.10)); 3 games give 50, 7 give 117. At icc_game_low 0.03 it would be 5 games, at icc_game_judgement 0.21 it is 29 |
| `bootstrap_resamples` | 2,000 | count | resamples of every cluster bootstrap | assumed: enough for a stable 95 % percentile interval; raised if two seeds disagree in the second decimal |

**One worked example of clustering** (computed by `tools/specgen/gold/power.py` when this page is made).

Decision K04 asks at least 75 % fine-coverage accuracy on 300 screens from 5 games. What can 300 screens show?

1. **If the 300 were independent.** The effective n is 300 and the test supports a tolerance of 0.065: a classifier whose true accuracy is exactly 75 % passes in 80 % of runs when "pass" means the lower bound is at or above 0.685.
2. **Screens of one possession are not independent.** He tags about 2.1 screens per possession. Two screens of one possession share the defence and the camera view, so their errors come together (`icc_same_possession` = 0.2, assumed). Design effect = 1 + (2 - 1) x 0.2 = 1.2. Effective n = 300 / 1.2 = 250. Tolerance supported: 0.071. This is the statement inside the five gold games, and it is the gate.
3. **Across games.** For games nobody labelled, the game is the cluster: 60 screens per game, `icc_game` = 0.06 (measured on sensor properties). Design effect = 1 + (60 - 1) x 0.06 = 4.54. Effective n = 66.1. Tolerance supported: 0.137. However many screens each game gets, five games cannot give more than 5 / 0.06 = 83.3333 effective labels.
4. **The bare point rule.** "At least 75 % observed on 300" passes a classifier at exactly 75 % in 53 % of runs: a coin flip. So the gate is read on the lower bound (open question OQ-GL-5).

The same sum for the identity sample of the gold-v1 definition: 2,000 player-frames on 3 games are 667 per game; across games the design effect is 40.96 and the effective n is 48.8. That is why every gate of this plan is read inside the gold games, and the statement across games is printed beside it and checked on the unseen hold game.

**The round numbers of the requirements, examined.** What the round numbers of the requirements can show, each by a power.shows call. The sets repeat the ones they own under n.named_n and the lint re-runs them.

| Where | Named | What it can show | Verdict |
|---|---|---|---|
| gold-v1 definition, identity | 2,000 player-frames on 3 games | across games: effective n 49, half-width 7 points; a zero would bound the wrong share at 6 %. It cannot see a swap at all: a swap of 2 frames is hit by a sparse sample with probability 0.2 % | kept as the balanced slice sample (266 per slice gives coverage to 6 points); the zero-swap claim needs the dense sample (GS-VIS-04) |
| gold-v1 definition, floor points | 200 frames | a p90 known to 4 points; supports a tolerance of 0.063 on a 0.90 share | enough for the p90 row if the 200 frames come from 200 different clips; too few per arena (67) to say anything per arena |
| K04, R-DF-16 | 300 screens from 5 games | inside the five games: effective n 250, tolerance 0.071. Across games: effective n 66, tolerance 0.137 (at the 0.21 of a judgement label: effective n 22). "At least 75 % on 300" as a point rule passes a classifier whose true accuracy is exactly 75 % in 53 % of runs, and one at 72 % in 14 % | kept (owner decision), read as lower bound >= 0.65; per fine class it shows nothing (23 screens per class on average) |
| R-ST-10 and five grammar files | 50 instances per class | half-width 11 points; tolerance 0.152 | can show a failure, not a pass. A class is scored on its own from 125 instances; below that it is reported with its interval |
| K16, R-SY-02, R-VA-10 and the 100-label rows | 100 labels | half-width 6 points on a 0.90 share, tolerance 0.084; a 98 % target needs 149 labels with zero misses | enough for a median or a 0.90 share with tolerance 0.10; not for any target at or above 0.97 |
| R-HR-06 | 5 % blind re-show | 59 re-shows with 0 disagreements are needed for a 95 % bound; 5 % of 200 items is 10 | replaced by max(5 %, 60 items) per label type (quality_control.reshow) |
| R-HR-14 | kappa on 50 shared possessions | a 95 % interval of +-0.20 at 85 % raw agreement: it cannot tell 0.60 from 0.80 | at least 100 shared items per label type (+-0.14) |

## 5. Every test has its labels

The research inventory holds 289 entries: 237 label test, 25 process, 13 audit, 10 gate row no hand label, 4 qa. 224 rows are served by the 33 sets below, 9 merged rows are carried by their parent and 4 are out of scope. No row is without a place and no set is without a row (acceptance ACC-GL-2). The inventory itself is private; its hash is `a930b5c55311`.

**The gates.**

| Gate | Name | Rows that need hand labels | Sets |
|---|---|---|---|
| G1 | player detection and filtering | R-DT-01, R-DT-02, R-ID-02 | GS-VIS-01, GS-VIS-02 |
| G2 | team assignment | R-DT-03 | GS-VIS-03 |
| G3 | jersey numbers and identity | R-ID-01, R-ID-04, R-ID-05, R-ID-06, R-ID-07, R-ID-08 | GS-VIS-03, GS-VIS-04, GS-VIS-05 |
| G4 | ball | R-BL-01, R-BL-02, R-BL-03, R-BL-04, R-BL-06 | GS-VIS-07, GS-VIS-08 |
| G5 | scoreboard and sync | R-SY-02 | GS-STA-01, GS-STA-02, GS-STA-03 |
| G6 | offense side and ball control | R-CG-06, R-MD-02 | GS-STA-04 |
| G7 | referee calls | R-RF-01 | GS-STA-05 |
| G8 | court mapping and game state | R-CG-03, R-CG-04, R-DT-04 | GS-VIS-09, GS-VIS-10 |

**Every served row: test, set, statistic, n** (254 lines for 224 rows). The statistic is the name of the test in the set record; the full text of what it computes is there. n is the size of the part the test reads.

| Row | Set | Statistic | Decision rule | Interval | Part | Labels | Clusters |
|---|---|---|---|---|---|---|---|
| R-AU-01 | GS-STA-05 | commentary word errors | `share_gate` | wilson | commentary words | 1,450 | 58 |
| R-AU-04 | GS-STA-05 | arena music flag | `share_gate` | wilson | music flags | 400 | 4 |
| R-AU-05 | GS-STA-05 | horns | `share_gate` | wilson | horns | 180 | 4 |
| R-AU-06 | GS-STA-05 | crowd reaction seconds | `share_gate` | wilson | crowd seconds | 125 | 125 |
| R-BL-01 | GS-VIS-07 | ball recall | `share_gate` | wilson | visible ball frames | 294 | 294 |
| R-BL-01 | GS-VIS-07 | ball precision | `share_gate` | wilson | visible ball frames | 294 | 294 |
| R-BL-02 | GS-VIS-07 | holder | `share_gate` | wilson | visible ball frames | 294 | 294 |
| R-BL-03 | GS-VIS-07 | ball state | `share_gate` | wilson | visible ball frames | 294 | 294 |
| R-BL-04 | GS-VIS-08 | pass start and catch times | `share_gate` | wilson | touches | 294 | 294 |
| R-BL-04 | GS-VIS-08 | shot release times | `share_gate` | wilson | shots | 294 | 294 |
| R-BL-06 | GS-VIS-08 | dribble count | `share_gate` | wilson | touches | 294 | 294 |
| R-BL-08 | GS-VIS-08 | rim contact | `share_gate` | wilson | shots | 294 | 294 |
| R-BL-09 | GS-STA-07 | out-of-bounds plays | `share_gate` | wilson | oob plays | 86 | 86 |
| R-CC-04 | GS-TAC-14 | sideline reactions | `share_gate` | wilson | coach clips | 125 | 125 |
| R-CC-09 | GS-VIS-09 | coach position | `percentile_gate` | wilson | coach points | 156 | 156 |
| R-CC-09 | GS-VIS-09 | coach in or out of the box | `share_gate` | wilson | coach box clips | 86 | 86 |
| R-CC-10 | GS-TAC-14 | bench counts | `reported` | exact | bench counts | 12 | 6 |
| R-CC-11 | GS-TAC-14 | conduct gestures | `share_gate` | wilson | conduct clips | 125 | 125 |
| R-CC-11 | GS-TAC-14 | technical fouls linked | `reported` | exact | player technicals | 3 | 6 |
| R-CG-03 | GS-VIS-09 | mapping error | `percentile_gate` | wilson | landmark points | 1,764 | 294 |
| R-CG-04 | GS-VIS-09 | foot-point error | `percentile_gate` | wilson | foot points | 2,940 | 294 |
| R-CG-06 | GS-STA-04 | basket attacked | `zero_gate` | exact | basket attacked | 30 | 15 |
| R-CG-08 | GS-VIS-09 | stated uncertainty covers the truth | `reported` | wilson | foot points | 2,940 | 294 |
| R-CH-03 | GS-TAC-02 | screen timing | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-CH-04 | GS-TAC-02 | screen timing | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-CH-05 | GS-TAC-07 | clean and late switches | `share_gate` | wilson | switch timing | 106 | 106 |
| R-CH-06 | GS-TAC-10 | first set after a timeout | `share_gate` | wilson | set chances | 125 | 125 |
| R-CO-01 | GS-TAC-13 | catch to first action | `share_gate` | wilson | catch to action | 125 | 125 |
| R-CO-02 | GS-TAC-13 | defensive reaction onset | `share_gate` | wilson | reaction onsets | 125 | 125 |
| R-CO-03 | GS-TAC-13 | anticipation | `reported` | exact | pre moved onsets | 25 | 125 |
| R-CO-09 | GS-TAC-02 | ball-screen attributes | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-DF-01 | GS-TAC-07 | matchup top-1 | `share_gate` | wilson | defender instants | 150 | 75 |
| R-DF-02 | GS-TAC-07 | help position, denial, passes away | `share_gate` | wilson | defender instants | 150 | 75 |
| R-DF-03 | GS-TAC-07 | rim protector | `share_gate` | wilson | defender instants | 150 | 75 |
| R-DF-05 | GS-TAC-08 | scheme changes | `reported` | exact | scheme changes | 20 | 5 |
| R-DF-07 | GS-TAC-02 | off-ball screen coverage | `share_gate` | wilson | off ball screens | 200 | 5 |
| R-DF-07b | GS-TAC-06 | post defense and doubles | `share_gate` | wilson | post items | 88 | 5 |
| R-DF-08 | GS-TAC-07 | reaction delay after a pass | `share_gate` | wilson | pass reactions | 125 | 125 |
| R-DF-12 | GS-TAC-08 | press seconds and press name | `reported` | exact | press possessions | 40 | 5 |
| R-DF-15 | GS-TAC-07 | defense primitives | `share_gate` | wilson | focal defender events | 175 | 59 |
| R-DF-16 | GS-TAC-02 | ball-screen coverage, coarse and fine (K04) | `share_gate` | wilson | ball screens | 300 | 5 |
| R-DF-18 | GS-TAC-08 | press seconds and press name | `reported` | exact | press possessions | 40 | 5 |
| R-DF-20 | GS-TAC-09 | transition defense | `share_gate` | wilson | breaks | 86 | 86 |
| R-DF-21 | GS-TAC-08 | MSU principles | `share_gate` | wilson | msu principle checks | 106 | 106 |
| R-DF-22 | GS-TAC-07 | help position, denial, passes away | `share_gate` | wilson | defender instants | 150 | 75 |
| R-DF-23 | GS-TAC-08 | pick-up point | `share_gate` | wilson | pickup class | 106 | 106 |
| R-DF-26 | GS-TAC-09 | get-back time and late start | `share_gate` | wilson | getback defenders | 150 | 75 |
| R-DF-28 | GS-TAC-07 | landing space | `share_gate` | wilson | jump shot landings | 106 | 106 |
| R-DF-29 | GS-TAC-06 | fronts and lob help | `share_gate` | wilson | post items | 88 | 5 |
| R-DQ-17 | GS-TAC-05 | stat-crew gap for assists | `reported` | cluster bootstrap | assist audit | 150 | 3 |
| R-DT-01 | GS-VIS-01 | recall of on-court players | `share_gate` | wilson | designated team boxes | 1,833 | 367 |
| R-DT-01 | GS-VIS-01 | precision of player detections | `share_gate` | wilson | designated team boxes | 1,833 | 367 |
| R-DT-02 | GS-VIS-01 | on-court players kept by the filter | `share_gate` | wilson | designated team boxes | 1,833 | 367 |
| R-DT-02 | GS-VIS-01 | non-players excluded | `share_gate` | wilson | other team ground points | 365 | 73 |
| R-DT-03 | GS-VIS-03 | team label, all pairings | `share_gate` | wilson | player team labels | 3,054 | 611 |
| R-DT-03 | GS-VIS-03 | team label per jersey pairing | `share_gate` | wilson | player team labels | 3,054 | 611 |
| R-DT-03 | GS-VIS-03 | referees | `share_gate` | wilson | referee boxes | 472 | 158 |
| R-DT-04 | GS-VIS-10 | HOTA | `mean_score` | cluster bootstrap | track clips | 25 | 25 |
| R-DT-05 | GS-VIS-04 | players on the court | `zero_gate` | exact | dense truth | 145,350 | 6 |
| R-DT-06 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 145,350 | 6 |
| R-DT-08 | GS-VIS-10 | speed on timed runs | `reported` | cluster bootstrap | line crossings | 49 | 49 |
| R-DT-10 | GS-VIS-02 | torso facing error | `percentile_gate` | wilson | facing arrows | 560 | 280 |
| R-DT-12 | GS-STA-06 | official roles and positions | `share_gate` | wilson | role frames | 172 | 58 |
| R-DT-12 | GS-STA-06 | rotations and switches | `share_gate` | wilson | rotations | 106 | 106 |
| R-DT-13 | GS-STA-07 | free-throw lane occupants | `share_gate` | wilson | ft formations | 65 | 65 |
| R-DT-14 | GS-STA-07 | throw-ins found, with attributes | `share_gate` | wilson | throw in first pass | 65 | 65 |
| R-DT-14b | GS-STA-07 | five-second throw-in count | `share_gate` | wilson | throw in counts | 86 | 86 |
| R-DT-14c | GS-STA-07 | throw-in formation | `share_gate` | wilson | frontcourt throw ins | 106 | 106 |
| R-DT-15 | GS-STA-07 | jumpers | `share_gate` | exact | opening tips | 16 | 16 |
| R-DT-16 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-17 | GS-VIS-01 | non-players on the floor during dead balls | `zero_gate` | exact | dead ball non players | 270 | - |
| R-DT-18 | GS-VIS-05 | accuracy per font | `reported` | wilson | gate top up windows | 369 | - |
| R-DT-19 | GS-STA-07 | throw-in spot | `share_gate` | wilson | frontcourt throw ins | 106 | 106 |
| R-DT-20 | GS-VIS-09 | stated uncertainty covers the truth | `reported` | wilson | foot points | 2,940 | 294 |
| R-DT-21 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-22 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-23 | GS-VIS-09 | stated uncertainty covers the truth | `reported` | wilson | foot points | 2,940 | 294 |
| R-DT-24 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 145,350 | 6 |
| R-EV-02 | GS-TAC-04 | passes found and typed | `share_gate` | wilson | passes | 175 | 59 |
| R-EV-04 | GS-VIS-08 | touch time | `share_gate` | wilson | touches | 294 | 294 |
| R-EV-05 | GS-TAC-04 | dribble moves | `share_gate` | wilson | dribble moves | 149 | 100 |
| R-EV-06 | GS-TAC-04 | drives found | `share_gate` | wilson | drives | 86 | 86 |
| R-EV-07 | GS-TAC-04 | shot family | `share_gate` | wilson | jumpers | 135 | 135 |
| R-EV-09 | GS-TAC-05 | deflections and loose balls | `reported` | exact | deflection marks | 26 | 144 |
| R-EV-15b | GS-STA-07 | after-timeout set and defense | `share_gate` | wilson | after timeout possessions | 98 | 7 |
| R-EV-19 | GS-TAC-05 | contest form | `share_gate` | wilson | contest form | 125 | 125 |
| R-EV-20 | GS-TAC-05 | rebound landing point and inside position | `percentile_gate` | wilson | rebound landings | 62 | 62 |
| R-EV-23 | GS-TAC-04 | dribble moves | `share_gate` | wilson | dribble moves | 149 | 100 |
| R-EV-24 | GS-TAC-04 | fakes | `reported` | exact | fakes | 36 | 144 |
| R-EV-25 | GS-TAC-04 | fakes | `reported` | exact | fakes | 36 | 144 |
| R-EV-26 | GS-TAC-04 | pass delivery | `share_gate` | wilson | passes | 175 | 59 |
| R-EV-27 | GS-TAC-04 | finish subtype | `share_gate` | wilson | finishes | 135 | 135 |
| R-EV-28 | GS-TAC-04 | jump-shot footwork | `share_gate` | wilson | jumpers | 135 | 135 |
| R-EV-29 | GS-TAC-05 | box-outs and contested rebounds | `share_gate` | wilson | rebound items | 106 | 106 |
| R-EV-29 | GS-TAC-05 | deflections and loose balls | `reported` | exact | deflection marks | 26 | 144 |
| R-EV-30 | GS-TAC-01 | official counts and the list of differences | `reported` | exact | core census | 66 | 3 |
| R-EV-30 | GS-TAC-01 | attribution fields | `reported` | wilson | gold v0 | 202 | 1 |
| R-ID-01 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| R-ID-02 | GS-VIS-02 | detection recall per orientation slice | `share_gate` | wilson | slice sample | 2,835 | 1,421 |
| R-ID-02 | GS-VIS-02 | identity per orientation slice | `share_gate` | wilson | slice sample | 2,835 | 1,421 |
| R-ID-04 | GS-VIS-05 | track-level number | `share_gate` | wilson | gate top up windows | 369 | - |
| R-ID-05 | GS-VIS-05 | readable-size curve | `reported` | cluster bootstrap | read rate windows | 386 | 386 |
| R-ID-06 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 145,350 | 6 |
| R-ID-07 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 145,350 | 6 |
| R-ID-08 | GS-VIS-03 | cross-team swaps | `zero_gate` | exact | player team labels | 3,054 | 611 |
| R-ID-13 | GS-VIS-04 | ablations | `paired_gain` | wilson | dense truth | 145,350 | 6 |
| R-ID-15 | GS-VIS-03 | synthetic kit images | `paired_gain` | wilson | player team labels | 3,054 | 611 |
| R-ID-16 | GS-VIS-06 | card items against the labels | `share_gate` | wilson | card items | 149 | 50 |
| R-ID-17 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| R-MB-01 | GS-STA-03 | makes found, by cue | `reported` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | make frame within 2 frames | `share_gate` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | make frame within 1 frame (stretch) | `reported` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | free-throw make frames | `share_gate` | wilson | free throw makes | 65 | 65 |
| R-MD-02 | GS-STA-04 | control state per frame | `share_gate` | wilson | possession intervals | 561 | 113 |
| R-MD-02 | GS-STA-04 | state changes within 0.2 s | `share_gate` | wilson | possession intervals | 561 | 113 |
| R-MD-03 | GS-STA-04 | inbound attributes | `share_gate` | wilson | inbounds | 188 | 188 |
| R-MD-26 | GS-STA-04 | frontcourt status time and clause | `share_gate` | wilson | crossings | 198 | 198 |
| R-MD-27 | GS-TAC-07 | help position, denial, passes away | `share_gate` | wilson | defender instants | 150 | 75 |
| R-MD-27 | GS-TAC-07 | tag on the roller | `share_gate` | wilson | screen tags | 125 | 125 |
| R-MM-02 | GS-VIS-04 | ablations | `paired_gain` | wilson | dense truth | 145,350 | 6 |
| R-MM-06 | GS-STA-07 | free-throw routine | `share_gate` | wilson | ft routines | 86 | 86 |
| R-MX-02 | GS-TAC-11 | mismatches | `reported` | exact | mismatches | 69 | 5 |
| R-MX-04 | GS-TAC-11 | mismatches | `reported` | exact | mismatches | 69 | 5 |
| R-PC-17 | GS-TAC-04 | shooting hand per player | `zero_gate` | exact | shooting hand players | 10 | 1 |
| R-PC-23 | GS-TAC-12 | play-by-play spot against the video spot | `share_gate` | wilson | shot spots | 86 | 86 |
| R-PL-07 | GS-VIS-08 | release time for the shot physics row | `share_gate` | wilson | shots | 294 | 294 |
| R-PL-19 | GS-VIS-08 | jumps of the shooter | `share_gate` | wilson | jump shot key moments | 86 | 86 |
| R-PL-20 | GS-TAC-03 | changes of direction | `share_gate` | wilson | cod cuts | 106 | 106 |
| R-PL-23 | GS-VIS-10 | metres covered | `percentile_gate` | cluster bootstrap | line crossings | 49 | 49 |
| R-PS-02 | GS-VIS-09 | foot-point error | `percentile_gate` | wilson | foot points | 2,940 | 294 |
| R-PS-03 | GS-TAC-11 | advance and crossing | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-04 | GS-TAC-11 | first pass | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-05 | GS-TAC-11 | first dribble | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-06 | GS-TAC-11 | first action | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-07 | GS-TAC-11 | side flow and counts | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-09 | GS-TAC-11 | matchups at the start | `share_gate` | wilson | initial matchups | 155 | 31 |
| R-PS-11 | GS-STA-02 | shot clock at the shot | `share_gate` | wilson | shot clock at shot | 65 | 65 |
| R-PS-12 | GS-TAC-11 | spot path | `share_gate` | wilson | spot path visits | 170 | 43 |
| R-PS-13 | GS-TAC-11 | side flow and counts | `share_gate` | wilson | chance starts | 115 | 5 |
| R-PS-14 | GS-TAC-04 | drive hand | `share_gate` | wilson | drives | 86 | 86 |
| R-PS-15 | GS-TAC-02 | ball-screen attributes | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-PS-18 | GS-TAC-11 | defender changes on the shooter | `share_gate` | wilson | shot chances | 86 | 86 |
| R-PS-19 | GS-TAC-11 | first dribble | `share_gate` | wilson | chance starts | 115 | 5 |
| R-RF-01 | GS-STA-05 | whistle recall | `share_gate` | wilson | whistles | 280 | 4 |
| R-RF-01 | GS-STA-05 | whistle precision | `share_gate` | wilson | whistles | 280 | 4 |
| R-RF-01 | GS-STA-05 | whistle onset | `share_gate` | wilson | whistles | 280 | 4 |
| R-RF-04 | GS-STA-06 | signals | `share_gate` | wilson | signals | 125 | 125 |
| R-RF-05 | GS-STA-06 | calling official | `share_gate` | wilson | calls | 125 | 125 |
| R-RF-08 | GS-STA-06 | block or charge | `reported` | cluster bootstrap | block charge calls | 35 | 35 |
| R-RF-11 | GS-STA-06 | contact mechanism | `share_gate` | wilson | calls | 125 | 125 |
| R-RF-12 | GS-STA-06 | signals | `share_gate` | wilson | signals | 125 | 125 |
| R-RF-14 | GS-STA-06 | suspected flops | `reported` | wilson | contact seen | 100 | 100 |
| R-RF-16 | GS-STA-06 | caller distance and primary area | `reported` | cluster bootstrap | official distance | 43 | 43 |
| R-RF-17 | GS-STA-06 | count starts | `share_gate` | wilson | official counts | 125 | 125 |
| R-RF-19 | GS-STA-05 | whistle latency | `share_gate` | wilson | call latency | 86 | 86 |
| R-SR-01 | GS-STA-01 | clock within 0.1 s where the bug is visible | `share_gate` | wilson | visible instants | 2,416 | 2,416 |
| R-SR-10 | GS-VIS-11 | replay recall in the state record | `zero_gate` | exact | replay segments | 300 | 6 |
| R-SR-17 | GS-STA-01 | clock-start trigger | `share_gate` | wilson | clock starts | 188 | 188 |
| R-SR-18 | GS-STA-04 | backcourt count | `share_gate` | wilson | crossings | 198 | 198 |
| R-SR-19 | GS-STA-04 | closely-guarded count | `share_gate` | wilson | closely guarded holds | 86 | 86 |
| R-ST-01 | GS-TAC-03 | primitives overall | `share_gate` | wilson | focal events | 501 | 167 |
| R-ST-02 | GS-TAC-02 | screen detection | `share_gate` | wilson | ball screens | 300 | 5 |
| R-ST-05 | GS-TAC-10 | set family, top-1 and top-3 | `share_gate` | wilson | set chances | 125 | 125 |
| R-ST-07 | GS-TAC-10 | phase boundaries | `share_gate` | wilson | phase boundaries | 104 | 52 |
| R-ST-08 | GS-TAC-10 | phase timing | `reported` | wilson | phase boundaries | 104 | 52 |
| R-ST-13 | GS-TAC-10 | learned classifier against templates | `paired_gain` | wilson | set chances | 125 | 125 |
| R-ST-18 | GS-TAC-03 | shared offense primitives | `reported` | exact | shared primitive marks | 42 | 167 |
| R-ST-19 | GS-TAC-10 | alignment | `share_gate` | wilson | set chances | 125 | 125 |
| R-ST-23 | GS-STA-07 | special-situation times | `share_gate` | wilson | throw in counts | 86 | 86 |
| R-ST-24 | GS-TAC-10 | zone and press offense | `reported` | exact | zone press chances | 40 | 5 |
| R-ST-26 | GS-TAC-04 | lobs | `reported` | exact | lobs | 20 | 5 |
| R-ST-28 | GS-TAC-03 | named cuts, one by one | `share_gate` | exact | class hit audit | 750 | 15 |
| R-ST-29 | GS-TAC-02 | ball-screen attributes | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-ST-30 | GS-TAC-02 | ball-screen attributes | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-ST-31 | GS-TAC-04 | first paint touch | `reported` | wilson | paint touch marks | 60 | 60 |
| R-ST-32 | GS-TAC-04 | ball reversals | `share_gate` | wilson | chance counts | 86 | 86 |
| R-ST-33 | GS-TAC-02 | ball-screen attributes | `share_gate` | wilson | attribute pass | 200 | 5 |
| R-ST-36 | GS-TAC-03 | locomotion classes | `share_gate` | wilson | locomotion windows | 500 | 500 |
| R-ST-37 | GS-TAC-10 | system and cycles | `share_gate` | wilson | set chances | 125 | 125 |
| R-ST-40 | GS-TAC-06 | post touches and seals | `share_gate` | wilson | post items | 88 | 5 |
| R-SY-02 | GS-STA-02 | play-by-play events within 1 s (gate table) | `share_gate` | wilson | pbp events | 558 | 372 |
| R-SY-02 | GS-STA-02 | median and 95th percentile of the error (row) | `percentile_gate` | cluster bootstrap | pbp events | 558 | 372 |
| R-SY-04 | GS-STA-04 | possession table | `share_gate` | wilson | possession intervals | 561 | 113 |
| R-SY-08 | GS-STA-01 | shot-clock resets | `share_gate` | wilson | shot clock resets | 507 | 507 |
| R-SY-11 | GS-STA-04 | typed transitions | `reported` | wilson | possession intervals | 561 | 113 |
| R-SY-14 | GS-STA-02 | score time after lag correction | `share_gate` | wilson | score lag | 208 | 4 |
| R-SY-14 | GS-STA-02 | lag of the clock-stop and shot-clock-reset fields | `reported` | cluster bootstrap | game clock stop lag | 41 | 41 |
| R-SY-14 | GS-STA-02 | lag of the team-foul and timeout counters | `reported` | cluster bootstrap | team foul lag | 43 | 43 |
| R-SY-16 | GS-STA-08 | lineups against video | `share_gate` | wilson | sub windows | 245 | 7 |
| R-SY-16 | GS-STA-08 | starting lineups | `reported` | exact | period start lineups | 14 | 7 |
| R-TR-01 | GS-TAC-09 | transition start | `share_gate` | wilson | changes | 172 | 172 |
| R-TR-03 | GS-TAC-09 | numbers each second | `share_gate` | wilson | numbers seconds | 129 | 65 |
| R-TR-04 | GS-TAC-09 | roles | `share_gate` | wilson | breaks | 86 | 86 |
| R-TR-08 | GS-TAC-09 | start and end of a break | `share_gate` | wilson | breaks | 86 | 86 |
| R-TR-09 | GS-TAC-09 | transition class | `share_gate` | wilson | changes | 172 | 172 |
| R-TR-10 | GS-TAC-09 | transition defense | `share_gate` | wilson | breaks | 86 | 86 |
| R-TR-12 | GS-TAC-09 | get-back time and late start | `share_gate` | wilson | getback defenders | 150 | 75 |
| R-TR-12b | GS-TAC-09 | transition defense | `share_gate` | wilson | breaks | 86 | 86 |
| R-TR-16 | GS-TAC-09 | opportunity and choice | `share_gate` | wilson | changes | 172 | 172 |
| R-TR-20 | GS-TAC-09 | phase times | `share_gate` | wilson | breaks | 86 | 86 |
| R-TR-25 | GS-TAC-09 | breaks stopped by a foul | `reported` | exact | foul stopped breaks | 12 | 5 |
| R-VA-04 | GS-VIS-10 | tracking scores per model version | `reported` | cluster bootstrap | game state clips | 5 | 5 |
| R-VA-10 | GS-STA-02 | timing gold registered | `reported` | wilson | pbp events | 558 | 372 |
| R-VI-02 | GS-STA-02 | clock discontinuities found | `zero_gate` | exact | clock discontinuities | 59 | 59 |
| R-VI-03 | GS-VIS-11 | main wide camera | `share_gate` | wilson | main camera frames | 1,273 | 849 |
| R-VI-04 | GS-VIS-11 | replay segments found | `zero_gate` | exact | replay segments | 300 | 6 |
| R-VI-04 | GS-VIS-11 | no event created from replay frames | `zero_gate` | exact | replay segments | 300 | 6 |
| R-VI-06 | GS-VIS-01 | recall inside usable possessions | `share_gate` | wilson | designated team boxes | 1,833 | 367 |
| R-VI-07 | GS-VIS-01 | false players from graphics | `zero_gate` | exact | graphic regions | 149 | 149 |
| R-VI-19 | GS-VIS-11 | camera view of non-main frames | `share_gate` | wilson | other frames | 1,042 | - |
| R-VI-21 | GS-VIS-11 | stat graphics | `share_gate` | wilson | stat graphics | 1,655 | 42 |
| R-VI-22 | GS-VIS-09 | secondary camera centres | `reported` | exact | secondary cameras | 15 | - |
| R-VL-05 | GS-TAC-13 | decision sign | `share_gate` | wilson | rated decisions | 135 | 135 |
| R-VL-15 | GS-TAC-09 | crash or retreat | `share_gate` | wilson | crash retreat | 128 | 64 |
| R-VL-17 | GS-TAC-07 | rim defender | `share_gate` | wilson | rim attempts | 86 | 86 |
| identity_pack:ACC-1 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| identity_pack:ACC-10 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 145,350 | 6 |
| identity_pack:ACC-2 | GS-VIS-04 | live swap events | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| identity_pack:ACC-3 | GS-VIS-04 | tracking and identity scores | `mean_score` | cluster bootstrap | dense truth | 145,350 | 6 |
| identity_pack:ACC-4 | GS-VIS-04 | coverage of locked labels | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:ACC-5 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| identity_pack:ACC-6 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 145,350 | 6 |
| identity_pack:ACC-8 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 145,350 | 6 |
| identity_pack:ACC-9 | GS-VIS-04 | coverage of locked labels | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:ACC-C1 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 145,350 | 6 |
| identity_pack:ACC-P1 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 145,350 | 6 |
| identity_pack:ACC-R2 | GS-VIS-09 | pairwise position noise | `percentile_gate` | cluster bootstrap | foot points | 2,940 | 294 |
| identity_pack:OQ-3 | GS-VIS-05 | readable share and the other read-rate inputs | `reported` | wilson | read rate windows | 386 | 386 |
| identity_pack:OQ-7 | GS-VIS-04 | single-crop rank-1 among teammates | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:gold_sample | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 145,350 | 6 |
| identity_pack:substitution_timing | GS-STA-08 | substitution lag | `reported` | cluster bootstrap | sub windows | 245 | 7 |
| identity_pack:substitution_timing | GS-STA-08 | play-by-play row errors | `reported` | wilson | sub windows | 245 | 7 |
| live_state:ACC-LS-G1 | GS-STA-01 | clock within 0.1 s where the bug is visible | `share_gate` | wilson | visible instants | 2,416 | 2,416 |
| live_state:ACC-LS-G1 | GS-STA-01 | hidden frames by age and grade | `reported` | wilson | hidden pinned instants | 423 | 423 |
| live_state:ACC-LS-G2 | GS-STA-03 | provisional makes confirmed or flagged | `zero_gate` | exact | field goal makes | 208 | 4 |
| live_state:cv_event_delay | GS-STA-03 | emit delay of a make | `reported` | cluster bootstrap | field goal makes | 208 | 4 |
| live_state:shot_type_decision_time | GS-VIS-11 | replay decision time | `percentile_gate` | wilson | replay segments | 300 | 6 |
| movement_grammar:ball_actions | GS-TAC-01 | live-ball turnover detector | `share_gate` | wilson | core census | 66 | 3 |
| movement_grammar:ball_actions | GS-TAC-04 | passes found and typed | `share_gate` | wilson | passes | 175 | 59 |
| movement_grammar:bigs | GS-TAC-02 | screener action and the bigs labels | `share_gate` | wilson | ball screens | 300 | 5 |
| movement_grammar:bigs | GS-TAC-06 | post touches and seals | `share_gate` | wilson | post items | 88 | 5 |
| movement_grammar:composition | GS-TAC-10 | set family, top-1 and top-3 | `share_gate` | wilson | set chances | 125 | 125 |
| movement_grammar:cuts | GS-TAC-03 | named cuts, one by one | `share_gate` | exact | class hit audit | 750 | 15 |
| movement_grammar:defense | GS-TAC-07 | matchup top-1 | `share_gate` | wilson | defender instants | 150 | 75 |
| movement_grammar:defense | GS-TAC-07 | reaction delay after a pass | `share_gate` | wilson | pass reactions | 125 | 125 |
| movement_grammar:defense | GS-TAC-07 | defense primitives | `share_gate` | wilson | focal defender events | 175 | 59 |
| movement_grammar:defense | GS-TAC-08 | scheme state | `reported` | cluster bootstrap | possession census | 675 | 5 |
| movement_grammar:kinematics | GS-TAC-03 | locomotion classes | `share_gate` | wilson | locomotion windows | 500 | 500 |
| movement_grammar:screens | GS-TAC-02 | screen detection | `share_gate` | wilson | ball screens | 300 | 5 |
| movement_grammar:transition | GS-TAC-09 | roles | `share_gate` | wilson | breaks | 86 | 86 |
| named_spots:floor_error | GS-VIS-09 | grounded foot and floor error by named spot | `reported` | wilson | grounded feet | 226 | 57 |
| named_spots:shot_clock_display | GS-STA-01 | shot-clock display convention | `reported` | cluster bootstrap | display convention | 35 | 35 |
| named_spots:sign_conventions | GS-TAC-12 | left and right of a provider | `zero_gate` | exact | corner three sides | 12 | 4 |
| named_spots:timing_windows | GS-TAC-12 | timing of lift, drift, shake, fill and the low man | `reported` | cluster bootstrap | drive responses | 207 | 86 |

**Merged rows** (served when the row that carries them is served).

| Merged row | Carried by |
|---|---|
| R-MM-03 | R-RF-01 |
| R-RF-15 | R-DT-12 |
| R-PL-08 | R-MM-06 |
| R-TR-02 | R-TR-20 |
| R-TR-05 | R-TR-09 |
| R-TR-13 | R-TR-20 |
| R-TR-15 | R-TR-04 |
| R-DF-10 | R-DF-20 |
| R-DF-06 | R-DF-16 |

**Out of scope** (rows that film labels cannot serve).

| Row | Class | Why |
|---|---|---|
| R-PC-05 | no film truth | asks a reference measurement of top speed and jump; one broadcast camera gives none |
| R-CG-11 | no film truth | asks ball, release and jump height in 3D; one camera gives no height truth |
| R-MM-04 | no film truth | asks a shot arc against a hand measurement; no 3D truth on film |
| R-CC-07 | excluded by owner | timeout purpose needs staff vocabulary; the row is excluded for now (OD-GL-4) |

**Gate rows that need no hand label.**

| Row | Its truth |
|---|---|
| R-ID-03 | play-by-play lineups (constraint check) |
| R-ID-09 | play-by-play lineups |
| R-BL-05 | play-by-play after sync |
| R-BL-07 | play-by-play and whistles |
| R-SY-01 | play-by-play at scoring events (the exactness of readings is GS-STA-01) |
| R-MD-08 | clock-map self-consistency |
| R-MD-04 | play-by-play possession count |
| R-RF-02 | play-by-play |
| R-RF-03 | play-by-play |
| R-DT-07 | self-check (off-screen estimate against the next sighting) |

**Rows met by a section of the pack, not by a set.**

| Row | Kind | Met by |
|---|---|---|
| R-HR-02 | quality check | protocol.review_windows |
| R-HR-06 | quality check | quality_control.reshow |
| R-HR-10 | quality check | quality_control.agreement |
| R-HR-14 | quality check | protocol.tools |
| R-RR-02 | process | versioning |
| R-HR-03 | process | game_pool.split_rules |
| R-HR-04 | process | budget |
| R-HR-05 | process | protocol.label_row_fields |
| R-HR-07 | process | versioning.never_trained_on |
| R-HR-08 | process | protocol.flow |
| R-HR-09 | process | outside this pack: the learning curve is a training report |
| R-HR-12 | process | protocol.flow |
| R-HR-15 | process | protocol.guide |
| R-HR-16 | process | protocol.labellers |
| R-VA-01 | process | versioning.freeze |
| R-VA-09 | process | versioning.regression |
| R-VA-11 | process | game_pool.split_rules |
| R-VA-16 | process | game_pool.selection_rule |
| R-VA-17 | process | versioning.gold_v0 |
| R-MM-05 | process | game_pool.split_rules |
| R-GT-01 | process | game_pool.roles |
| R-GT-02 | process | outside this pack: robustness re-runs read gold-v1 but need no new label |
| R-GT-03 | process | game_pool.selection_rule |
| R-ID-14 | process | outside this pack: per-player identity weakness is a queue input |
| R-ST-10 | process | statistics.round_numbers_examined |
| R-AS-05 | process | outside this pack: no label |
| R-PR-04 | process | game_pool.split_rules |
| views:ACC-VW-B1 | process | protocol.label_row_fields |
| data_platform:none | process | outside this pack: no acceptance row of the data platform names a hand-labelled sample |
| R-DQ-15 | one-off audit | one-off audit |
| R-VZ-02 | one-off audit | one-off audit (20 numbers; views:ACC-VW-N1 asks 20 per view) |
| R-VZ-10 | one-off audit | one-off audit |
| R-EN-04 | one-off audit | one-off audit |
| R-AS-01 | one-off audit | one-off audit |
| R-RF-18 | one-off audit | one-off audit |
| R-MR-02 | one-off audit | one-off audit |
| R-CG-07 | one-off audit | one-off audit |
| R-MD-31 | one-off audit | one-off audit (staff-dependent) |
| R-GU-04 | one-off audit | one-off audit (staff-dependent) |
| R-RF-21 | one-off audit | one-off audit |
| R-SY-09 | one-off audit | one-off audit |
| views:ACC-VW-N1 | one-off audit | one-off audit (number links) |

## 6. Vision sets (gates G1 to G4, G8 and the identity pack)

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

Gate or phase G1; unit box; order 2; minimum schedule: yes; 6,297 labels; 9.52 h.

**One label.** Where the on-court players are on a still, and what must never be taken for one. On each gold frame of the set (stage 1: the first 367 of the list; stage 2: the other 368) the sampler names one team (home or away, in turn). The owner draws a box around each on-court player of that team, by four extreme clicks, and clicks the ground point of each on-court player of the other team, so that every player of the frame is known. Two small parts add the cases the gate rows name: people who are not players but stand on the floor during a dead ball (mascot, cheer, band, staff, trainer), and broadcast graphics that show a person. One label is one box, one ground point or one graphic rectangle.

**How many and why.** Cluster unit: frame: the five boxed players of one still. Intra-cluster correlation 0.2 (assumed); design effect 1.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| designated team boxes | 1,833 | 367 | `plan(target=0.99, tolerance=0.01, icc=0.2, cluster_size=5)` | 1,018 effective boxes for the recall row with the bound at 98 %; times 1.8 for five players per frame. The owner chose this size on 3 Dec 2026 (OQ-V1) |
| designated team boxes stage 2 | 1,840 | 368 | `census(count_per_cluster=5, clusters=368)` | with stage 1 it gives the 3,672 boxes of power.plan(0.995, 0.005, icc 0.2, cluster_size 5): the "at most 0.5 % lost" row with the bound at 99 %, and the 3,054 boxes G2 asks |
| other team ground points | 365 | 73 | `census(count_per_cluster=5, clusters=73)` | stage 1: ground points of the other team on the 73 boxed frames that are not floor-point frames (there GS-VIS-09 already holds all ten) |
| other team ground points stage 2 | 1,840 | 368 | `census(count_per_cluster=5, clusters=368)` | stage 2: ground points of the other team on frames 368-735 |
| dead ball non players | 270 | - | `census(count_per_cluster=90, clusters=3)` | assumed 15 stretches per game with 6 people each; the breaks of these replays are shortened, so the count found may be lower and is reported |
| graphic regions | 149 | 149 | `zero_failure_plan(target=0.98)` | one rectangle per graphic that shows a person (lower third, replay wipe, sponsor card) over main-camera play |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; time block: first half early 0.25, first half late 0.25, second half early 0.375, last five minutes 0.125; play phase: half court 0.69, transition window 0.11, shot and rebound window 0.15, restart set up 0.05.
- **Pre-label.** Allowed. By: session: proposes the stills, the candidate dead-ball stretches and the candidate graphics. Boxes may be proposed by a public person detector, by inference only, once it has passed the pilot (OQ-V2, accepted 3 Dec 2026; the build freeze that forbade running a detector was lifted the same day). Never shown: a box from the system under test, or from a detector that shares its weights or was chosen by a bake-off on these games; a box shown before he has keyed how many players he sees.
- **Seconds.** Mean 5.443 s per label. Work items: boxes of the designated team 1,833 x 7 s (published); boxes of the designated team, stage 2 1,840 x 7 s (published); ground points of the other team 73 x 6 s (published); ground points of the other team, stage 2 368 x 6 s (published); count and phase keys 367 x 3 s (assumed); count and phase keys, stage 2 368 x 3 s (assumed); dead-ball boxes 270 x 7 s (published); graphic rectangles 149 x 7 s (published); dead-ball and graphic stills opened 194 x 3 s (assumed); rejected draws 65 x 1.5 s (assumed); rejected draws, stage 2 65 x 1.5 s (assumed).
- **Hours.** 9.52 h of active time. hours stage1: 5 h (the work items of stage 1: what both schedules count); hours if pre label opens: 3.3 h (stage 1 if proposed boxes pass the pilot: 1.6 s to check a box and 7 s to redraw an assumed 30 % of them is 3.7 s per box, which saves 1.7 h on 1,833 boxes).
- **Agreement.** box: share of re-shown boxes with intersection over union at or above 0.7 against the first box (at least 0.95); count: share of re-shown frames with the same number of on-court players (at least 0.95).
- **Exists already.** none: no box exists. Reusable: the ground points of GS-VIS-09 on frames 1-294; the play-by-play times for the phase windows.

### GS-VIS-02 Orientation slices and torso facing

Gate or phase G1; unit player-frame; order 8; minimum schedule: yes; 2,835 labels; 4.36 h.

**One label.** One on-court player on one still, with his box and three things about his body: the orientation slice (one of the seven of R-ID-02), where his chest points (an arrow on the floor plane), and his stance. The slice part is a balanced sample, 405 player-frames per slice, because every slice needs its own verdict. Common slices come from the boxes of GS-VIS-01. Rare slices (bent over, airborne, on the floor) are topped up from play-by-play windows where they happen.

**How many and why.** Cluster unit: frame: at most two player-frames of one slice per still. Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| slice sample | 2,835 | 1,421 | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=2, strata=7)` | 337 effective per slice, times 1.2 for two players per still, times 7 slices |
| facing arrows | 560 | 280 | `half_width_plan(p=0.5, half_width=0.1, icc=0.2, cluster_size=2, strata=5)` | the share within 20 degrees known to 10 points in each of five slices |

- **Strata.** orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142; game: G01 0.334, G02 0.333, G03 0.333; source: gold frame 0.649, event window top up 0.351.
- **Pre-label.** Allowed. By: session: proposes the top-up windows from the play-by-play. The slice is proposed only after the pilot. Never shown: a facing angle from the pose model under test.
- **Seconds.** Mean 5.54 s per label. Work items: slice keys on gold frames 1,101 x 2 s (assumed); slice keys on gold frames, stage 2 1,104 x 2 s (assumed); top-up stills found 331 x 10 s (assumed); top-up boxes 661 x 7 s (published); facing arrows with stance keys 560 x 6 s (assumed).
- **Hours.** 4.36 h of active time. hours stage1: 3.75 h (everything but the slice keys on frames 368-735); hours if pre label opens: 3.1 h (slice keys become confirms at an assumed 1 s and top-up boxes at 3.7 s).
- **Agreement.** class: Cohen's kappa of the orientation slice between the first key and the blind re-show, with the confusion table (at least 0.8); class: Cohen's kappa of the facing sector (eight sectors of 45 degrees) between the two arrows; the median difference in degrees is printed beside it (at least 0.8).
- **Exists already.** none. Reusable: the boxes of GS-VIS-01; the court mapping of GS-VIS-09 on frames 1-294 turns an image arrow into a floor direction.

### GS-VIS-03 Team labels by jersey pairing

Gate or phase G2; unit box; order 9; minimum schedule: yes; 3,542 labels; 1.18 h.

**One label.** The team of every box. For the players this is no new mark: a box of GS-VIS-01 was drawn for the team the sampler named, so it carries home or away. New here are the referees, boxed on the first 158 gold frames, and one label per recording of the pool: the kit colours of both teams, which is the jersey pairing nobody has written down.

**How many and why.** Cluster unit: frame: the five boxed team-mates of one still. Intra-cluster correlation 0.5 (assumed); design effect 3.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| player team labels | 3,054 | 611 | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=5)` | 1,018 effective labels, times 3.0 for five team-mates per frame |
| referee boxes | 472 | 158 | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=3)` | boxes of the referees in view |
| kit labels | 16 | - | `census(count_per_cluster=16, clusters=1)` | kit colours of both teams, once per coded gold game other than the hold game |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; team: home 0.5, away 0.5.
- **Pre-label.** Allowed. By: session: the team of a player box is set by the sampler's named team, not guessed. Referee boxes are proposed only after the box pilot of GS-VIS-01. Never shown: a team guessed from colour by a model.
- **Seconds.** Mean 1.204 s per label. Work items: referee boxes 472 x 7 s (published); kit colours per recording 16 x 60 s (assumed).
- **Hours.** 1.18 h of active time.
- **Agreement.** class: Cohen's kappa of the class (home, away, referee) on re-shown boxes (at least 0.8); box: share of re-shown referee boxes at intersection over union 0.7 (at least 0.95).
- **Exists already.** none; the registry has no kit column. Reusable: every player box of GS-VIS-01.

### GS-VIS-04 Identity player-frames

Gate or phase G3; unit player-frame; order 10; minimum schedule: yes; 145,350 labels; 7.89 h.

**One label.** Who each on-court player is, on hand-verified tracks. Two parts with two jobs. The DENSE part is the identity pack's gold sample: stretches of live play in which every player has a hand-verified track, with truth on every frame near cuts, chain boundaries and encounters and at 2 Hz elsewhere. It is the exposure in which a swap can be seen, so it carries the zero. The SLICE part is the 2,000 player-frames of the gold-v1 definition, re-sized: a balanced sample over the seven body orientations, drawn from inside the dense part, which adds one label (the orientation) and carries the coverage figure per slice.

**How many and why.** Cluster unit: frame (slice part: two player-frames per sampled frame); game for the event counts of the dense part. Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| dense truth | 145,350 | 6 | `zero_event_plan(max_rate=0.025, units_per_exposure=1,200, round_exposure_to=25, exposure_share=0.8075)` | max_rate 0.025 = one event per 40 live minutes (one game); 119.8 minutes must count; 0.8075 of the sampled minutes are expected to (main camera 0.85, kept 0.95), so 148.4 clock minutes are sampled, rounded up to 25 per game on six games: 150, of which 121.1 count; 1,200 grid player-frames per minute that counts |
| slice sample | 1,862 | 931 | `half_width_plan(p=0.3, half_width=0.06, icc=0.2, cluster_size=2, strata=7)` | coverage near 0.30 (the identity harness reaches 0.29-0.38 of in-view frames with near-perfect cues), known to 6 points per slice |

**Exposure of the zero.** Only main-camera frames carry identity truth, and items may be excluded. The exposure of the zero is the main-camera live minutes that are left, measured on the verified tracks and printed beside the bound. The plan divides the exposure the bound needs by the share expected to count. Main-camera share: 0.85 (assumed: the estimate of GS-VIS-01 that 15 % of draws made while the clock runs show another camera; counted on the first 100 draws of the gold frames and on the shot-type instants (GS-VIS-11), then this plan is re-run). **Break-even.** The 150 sampled clock minutes hold 121.1 minutes that count at the assumed main-camera share of 0.85, and 119.83 are needed: a margin of 1.1 %. The margin is gone at a main-camera share of 0.841 (an exposure share of 0.7989). The assumed 0.85 is 0.009 above that. **If the counted share is lower.** The main-camera share is counted on the first 100 draws of the gold frames that are made while the clock runs (orders 1 and 2, long before this set at order 10), and again on the shot-type instants (GS-VIS-11) when they are keyed. A counted share below 0.841 is the trigger. At or above it the plan stands. The dense part is re-sized before its first block is labelled. Clock minutes per game = the fewest whole minutes m with 6 x m x counted share x 0.95 at or above 119.83 (power.zero_event_plan with exposure_share = counted share x 0.95; gllib.dense_minutes_per_game). The sampler takes the added minutes from the next block of the same seeded order of each game. The added hours are printed before any of them is labelled: 0.25 h of the owner's time for each added minute per game (72 encounter checks and 120 stretch-start picks on the six games, at the rates of the work items). The claim "fewer than 1.0 swap events per game" is not printed on less than 119.83 measured minutes that count. With less, the bound printed is the one the measured exposure gives (test zero wrong locked labels).

- **Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; time block: first half early 0.2, first half late 0.2, second half early 0.4, last five minutes 0.2; orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142.
- **Pre-label.** Allowed. By: session: boxes and tracks proposed from key frames it has stepped through; the roster pick of a stretch start prefilled from the stretch before and the play-by-play lineup. Never shown: an identity taken from a chain of the system under test; any face cue or headshot; a jersey number guess shown before GS-VIS-05 has measured the read rate.
- **Seconds.** Mean 0.1953 s per label. Work items: stretch starts 3,000 x 4 s (assumed); encounter checks 1,800 x 6 s (assumed); orientation slices 1,862 x 3 s (assumed).
- **Hours.** 7.89 h of active time.
- **Agreement.** identity: share of re-shown stretch starts and encounter checks with the same player (at least 1).
- **Exists already.** none: no identity label exists. Reusable: nothing. The play-by-play lineups are a check (CC-03), not labels.

### GS-VIS-05 Jersey numbers and the readable share

Gate or phase G3; unit track; order 6; minimum schedule: yes; 755 labels; 6.29 h.

**One label.** One player followed by eye through one 6 s window of main-camera play. The label is his true number, the stretches of the window in which a person can read that number on the single frame (each marked full or partial, front or back), and his height in pixels. No system is needed to get the first answer: the share of frames with a readable number, the readable stretches per visible second and the share of 6 s windows with none come from the labels alone. They are the first of the three identity inputs that must be measured before any tuning, and they decide whether the dense identity set is worth its cost on the recordings we have.

**How many and why.** Cluster unit: window: one player for 6 s. Windows are at least 10 s apart, so no two share a clip. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| read rate windows | 386 | 386 | `half_width_plan(p=0.5, half_width=0.07, strata=2)` | a share near one half known to 7 points, twice |
| gate top up windows | 369 | - | `census(count_per_cluster=123, clusters=3)` | 562 core windows in all (337 / 0.6), less the 193 of the first part. Re-sized as 337 / s - 193 once the first part has measured s |

- **Strata.** recording: core 720p30 0.744, source tier replay 1080p 0.256; team: home 0.5, away 0.5; time block: first half early 0.25, first half late 0.25, second half early 0.375, last five minutes 0.125.
- **Pre-label.** Allowed. By: session: cuts the windows and offers the ten numbers on the court from the play-by-play lineup as a pick list. Never shown: a number from the reader under test; any face cue.
- **Seconds.** Mean 30 s per label. Work items: windows 755 x 30 s (assumed).
- **Hours.** 6.29 h of active time. hours first step: 3.22 h (the 386 read-rate windows alone: they answer OQ-GL-1).
- **Agreement.** reading: share of re-shown windows with the same number (at least 0.995); class: Cohen's kappa of "the window has a readable stretch" between the two passes; the difference in readable frames is printed (at least 0.8).
- **Exists already.** none: no jersey label exists. Reusable: the play-by-play lineups, as pick list and check.

### GS-VIS-06 Appearance card items

Gate or phase P1; unit item; order 33; minimum schedule: no; 149 labels; 0.21 h.

**One label.** One clothing item of one player in one game, as the appearance card stores it: shoe colour, headband, tights. The row still asks for protective equipment. The identity pack dropped that on the owner's word (health-adjacent, not an identity cue), and this pack labels no health cue. So the set covers the three clothing fields only, and it is the first candidate to be cut.

**How many and why.** Cluster unit: player-game: the three items of one card. Intra-cluster correlation 0.2 (assumed); design effect 1.4.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| card items | 149 | 50 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=3)` | three clothing items for each sampled player-game |

- **Strata.** game: G01 0.34, G02 0.33, G03 0.33; team: home 0.5, away 0.5.
- **Pre-label.** Allowed. By: session: picks a clear main-camera still of the player; no value is filled in. Never shown: any health-adjacent item.
- **Seconds.** Mean 5.03 s per label. Work items: player-games 50 x 15 s (assumed).
- **Hours.** 0.21 h of active time.
- **Agreement.** class: Cohen's kappa per item between the first label and the blind re-show (at least 0.75).
- **Exists already.** none. Reusable: the box score for the list of player-games.

### GS-VIS-07 Ball on sampled frames

Gate or phase G4; unit frame; order 11; minimum schedule: yes; 392 labels; 1.31 h.

**One label.** The ball on one still: whether it can be seen, where its centre is, who holds it and what state it is in. The stills are the first 392 gold frames, so each one already has its players marked. He looks at a strip of 2 s around the still, because a state (passed, loose) cannot be read from one frame.

**How many and why.** Cluster unit: frame: stills are at least 5 s apart. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| visible ball frames | 294 | 294 | `plan(target=0.9, tolerance=0.05)` | stills on which the ball can be seen |
| frames without visible ball | 98 | - | `census(count_per_cluster=98, clusters=1)` | he goes down the list until 294 visible balls are reached; at an assumed visible share of 0.75 that is 392 stills. The share is printed after the first 100 |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; play phase: half court 0.69, transition window 0.11, shot and rebound window 0.15, restart set up 0.05.
- **Pre-label.** Allowed. By: session: none until the pilot; the still and its 2 s strip are prepared. Never shown: a ball position from the detector under test.
- **Seconds.** Mean 12 s per label. Work items: ball stills 392 x 12 s (assumed).
- **Hours.** 1.31 h of active time.
- **Agreement.** class: Cohen's kappa of the ball state between the first label and the blind re-show (at least 0.8); point: median distance between the two ball clicks, in metres at the ball (at most 0.1).
- **Exists already.** none. Reusable: the gold frames with their player marks; the flights of GS-VIS-08; the control intervals of GS-STA-04 as a cross-check of state.

### GS-VIS-08 Ball event times, touches and rim contact

Gate or phase G4; unit event; order 12; minimum schedule: yes; 588 labels; 5.11 h.

**One label.** Two kinds of item, each marked by stepping frames. A touch item is one player's touch of the ball: the frame the pass to him leaves the passer, the frame he catches it, how many times he dribbles, with which hand, and the frame the ball leaves him again (pass, shot or turnover). A shot item is one field-goal try: the release frame and, for a miss, what the ball hit. One touch item gives a pass start, a catch, a touch time and a dribble count at once. On 86 of the shot items that are jump shots four more frames are marked, the key moments the movement fingerprint reads: the dip, the set point, the take-off and the landing. On 30 of those the twelve joints of the shooter are clicked at the release, so that the error of the pose model can be stated.

**How many and why.** Cluster unit: possession: one touch item per sampled possession; shots are their own draw. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| touches | 294 | 294 | `plan(target=0.9, tolerance=0.05)` | touch items, one per sampled possession |
| shots | 294 | 294 | `plan(target=0.9, tolerance=0.05)` | field-goal tries drawn from the play-by-play shot rows |
| jump shot key moments | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | a 0.90 share at the class tolerance; the same 86 carry the jump recall and the flight time of R-PL-19 |
| release body points | 360 | 30 | `census(count_per_cluster=12, clusters=30)` | assumed: 30 shots, the smallest sample the pack takes for an agreement figure; grown if the first reading is used for more than a report |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; touch start: pass 0.85, rebound steal or throw in 0.15; shot result: make 0.45, miss 0.55.
- **Pre-label.** Allowed. By: session: cuts the clip from the play-by-play row and the clock map (a machine reading); no frame is proposed. Never shown: an event time from the tracker under test.
- **Seconds.** Mean 31.3 s per label. Work items: touch items 294 x 37 s (assumed); next catches 44 x 8 s (assumed); shot items 294 x 13 s (assumed); jump-shot key moments 86 x 32 s (assumed); body points at the release 30 x 20 s (published).
- **Hours.** 5.11 h of active time. hours split: gate parts 4.18, other parts 0.93 (G4 reads the touch and shot items; the key moments and the body points serve the movement fingerprint (L6) and R-PL-19).
- **Agreement.** time: share of re-shown marks within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); count: share of re-shown touches with the same dribble count (at least 0.95); class: Cohen's kappa of the rim contact class (at least 0.8).
- **Exists already.** none. Reusable: the play-by-play shot rows as the shot frame; the possession cut; the clock maps.

### GS-VIS-09 Floor points and court mapping error

Gate or phase G8; unit point; order 1; minimum schedule: yes; 5,255 labels; 3.56 h.

**One label.** Clicked points on a still. First, six painted court landmarks, each with its name: their true place on the court is known from the court file, so they give the mapping error of that frame with no further truth. Second, the ground point of every on-court player: mapped through the six landmarks it is the player's true floor position, to about 0.1 m. The frames are the first 294 gold frames. On the same stills the two edges of every rim in view are clicked: the build scores the rim as a detection class and nothing else in gold marks it in the image. Three small parts serve single rows: which feet are on the floor, the head coach's ground point, and a hand estimate of where each secondary camera stands.

**How many and why.** Cluster unit: frame: all points of one still share one camera pose. Intra-cluster correlation 0.2 (assumed); design effect 2.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| landmark points | 1,764 | 294 | `plan(target=0.9, tolerance=0.05, icc=1, cluster_size=6)` | six named landmarks on each of 294 frames |
| foot points | 2,940 | 294 | `census(count_per_cluster=10, clusters=294)` | all ten, not a few: it costs 10.5 s a frame, needs no rule for choosing players, and gives the pairs per game that ACC-R2 reads |
| rim marks | 294 | 294 | `census(count_per_cluster=1, clusters=294)` | every still of the floor-point pass; 188 would do for a 0.95 share at the gate tolerance, and the stills are open anyway |
| grounded feet | 226 | 57 | `half_width_plan(p=0.9, half_width=0.05, icc=0.2, cluster_size=4)` | left and right foot on the floor or not, for two random players on 57 frames |
| coach points | 156 | 156 | `plan(target=0.5, tolerance=0.1)` | ground point of a head coach in view |
| coach box clips | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | clips of 5 s labelled in or out of the coaching box |
| secondary cameras | 15 | - | `census(count_per_cluster=5, clusters=3)` | assumed five cameras per venue; the count found is reported |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; camera pose: half court left 0.38, half court right 0.38, midcourt pan 0.16, tight zoom 0.08.
- **Pre-label.** Allowed. By: session: none; the tool asks for landmarks by name. Never shown: a landmark or a ground point from the court mapping or the detector under test.
- **Seconds.** Mean 2.439 s per label. Work items: landmark frames 294 x 18 s (assumed); ground points 294 x 10.5 s (published); grounded feet 226 x 1.5 s (assumed); rim marks 294 x 3.3 s (published); coach points 156 x 3 s (assumed); coach clips 86 x 10 s (measured); secondary cameras 15 x 120 s (assumed).
- **Hours.** 3.56 h of active time. hours gate parts: 2.69 h (landmarks, ground points, grounded feet and the rim: what G8 and the L1 and L2 numbers of the build need. The coach and camera parts serve two Should rows of later phases and can wait).
- **Agreement.** point: median distance in metres on the court between the first click and the re-click of the same landmark or player (at most 0.1 m); class: Cohen's kappa of the foot keys and of the in-or-out label (at least 0.8).
- **Exists already.** none: no floor point exists. Reusable: config/court_ncaa_men.yaml gives every landmark its coordinates.

### GS-VIS-10 Track clips for tracking scores

Gate or phase G8; unit clip; order 3; minimum schedule: yes; 74 labels; 1.77 h.

**One label.** A clip is 30 s of main-camera play in which every on-court player has a hand-verified track: a box on each frame and one id from entry to exit, checked through every encounter. Tracking scores are means over such clips, and they are the only L3 truth of the build (track purity, breaks per minute). The 25 clips carry their own tracks: this set does not wait for the dense identity set. They lie inside the dense blocks of the three core games, so that GS-VIS-04, if it is labelled, takes these tracks as they are. Three things are added: a check of box tightness, court landmarks once a second on five clips, for the score that also asks where a player stands, and 49 runs of one player between two painted lines with both crossing frames. A run over a known distance in a marked time is the only speed and distance truth one camera gives.

**How many and why.** Cluster unit: clip: one score per clip. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| track clips | 25 | 25 | `mean_plan(sd=0.1, half_width=0.04)` | a mean known to 0.04 if single clips scatter by 0.10 (assumed until the first model run prints the spread) |
| game state clips | 5 | 5 | `mean_plan(sd=0.1, half_width=0.09)` | clips that also carry court landmarks once a second |
| box audit | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | the box agreement the pack asks of gate labels: 0.95 at intersection over union 0.7 |
| line crossings | 49 | 49 | `mean_plan(sd=0.05, half_width=0.014)` | assumed spread of the relative distance error 5 %; the mean known to 1.4 %. R-PL-23 names 50, R-DT-08 names 20 |

- **Strata.** game: G01 0.32, G02 0.32, G03 0.36; clip kind: half court set 0.4, transition 0.3, crowded paint 0.3.
- **Pre-label.** Allowed. By: session: boxes and tracks of the 25 clips, proposed from key frames it has stepped through; the roster pick of a track start prefilled from the play-by-play lineup. He verifies every track. No crossing frame of a run is proposed. Never shown: a track or a box from the tracker under test; an identity taken from a chain of the system under test; any face cue.
- **Seconds.** Mean 86.34 s per label. Work items: track starts 250 x 4 s (assumed); track encounter checks 150 x 6 s (assumed); box audit 188 x 3 s (assumed); landmark frames of the game-state clips 150 x 18 s (assumed); line crossings 49 x 25 s (assumed).
- **Hours.** 1.77 h of active time. hours split: gate parts 1.43, other parts 0.34 (G8 reads the track clips with their audit and landmarks; the runs serve R-DT-08 and R-PL-23 and the speed number of M0).
- **Agreement.** box: share of audited boxes with intersection over union at or above 0.7 between the stored box and his (at least 0.95); identity: share of re-shown track starts and encounter checks with the same players (at least 1); time: share of re-marked crossing frames within 2 frames (at least 0.95).
- **Exists already.** none. Reusable: nothing yet. The dense identity set, if labelled, takes the tracks of these clips; the painted distances come from config/court_ncaa_men.yaml.

### GS-VIS-11 Camera shot type, replays and stat graphics

Gate or phase P1; unit interval; order 17; minimum schedule: no; 4,270 labels; 5.73 h.

**One label.** Three kinds of label about what the broadcast shows. A frame label: the shot type of one sampled instant (nine classes), and for an instant that is not the main camera, the camera view. A replay segment: its first and last frame, found as a census on six games, because a missed replay is the costly error (a replayed basket must never score twice). A stat graphic: its text, typed out. No census of every camera cut is asked: the other vision sets reject a non-main still at the draw, with one key.

**How many and why.** Cluster unit: camera interval: about 1.5 sampled instants fall into one unbroken main-camera interval. Intra-cluster correlation 0.5 (assumed); design effect 1.25.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| main camera frames | 1,273 | 849 | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=1.5)` | 1,018 effective instants, times 1.25 |
| other frames | 1,042 | - | `census(count_per_cluster=1,042, clusters=1)` | he labels instants down the list until 1,273 are main camera; at an assumed main-camera share of 0.55 that is 2,315 instants. The share is printed after the first 200 |
| replay segments | 300 | 6 | `census(count_per_cluster=50, clusters=6)` | a census: an assumed 50 segments per game on six games (counted on the first game). The zero rule of R-SR-10 needs 299 with none missed (derived sizes below); six games, because three hold about 150 |
| stat graphics | 1,655 | 42 | `plan(target=0.95, tolerance=0.05, icc=0.2, cluster_size=40)` | characters of typed stat graphics |

- **Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; frame class: main wide 0.55, other 0.45.
- **Pre-label.** Allowed. By: session: a candidate list of replay segments. No shot type and no boundary frame is filled in. Never shown: a shot type from the classifier under test.
- **Seconds.** Mean 4.835 s per label. Work items: shot type of sampled instants 2,315 x 4 s (assumed); camera view of non-main instants 1,042 x 2 s (assumed); replay segments 300 x 20 s (assumed); scan of dead-ball time 3 x 540 s (measured); stat graphics 42 x 40 s (assumed).
- **Hours.** 5.73 h of active time. hours replay part: 2.12 h (replay segments and the scan: the part the live-state pack waits for); hours live play part: 3.15 h (the shot type and the camera view of the 2,315 sampled instants: the hand-checked sample of L0 (which frames are live main-camera play)).
- **Agreement.** class: Cohen's kappa of the shot type between the first key and the blind re-show, with the confusion table (at least 0.8); time: share of re-stepped replay starts within 2 frames (at least 0.95); reading: share of re-typed graphic lines that are identical (at least 0.98).
- **Exists already.** none: no shot-type label exists. Reusable: the 1 fps stills and the hidden-scorebug stretches of the live-state measurements, as hints for the candidate list.

## 7. State sets (gates G5 to G7 and the live-state pack)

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

Gate or phase G5; unit instant; order 13; minimum schedule: yes; 3,534 labels; 7.44 h.

**One label.** The clock the scorebug shows, to the frame. R-SR-01 asks the clock state on every frame, right within 0.1 s on 99.5 % of them. One game has about 132,000 frames in period, and above 1:00 the bug shows whole seconds, so truth cannot be a label per frame. Truth is a sample of INSTANTS: one video frame, the reading on it, and the two tick frames (the frames on which the digit changes) that bracket it. Between two ticks the clock is known to one frame. The same items carry the shot clock, the running flag and the period. Three smaller parts add the clock starts with their trigger, the shot-clock resets with their cause, and instants inside hidden stretches whose clock is pinned by the readings on both sides.

**How many and why.** Cluster unit: clock run (the stretch between a start and a stop of the game clock, or between a stop and a start); one instant per run, and a further one in the longest runs where a game has fewer runs than instants. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| visible instants | 2,416 | 2,416 | `plan(target=0.995, tolerance=0.0075, icc=0.5, cluster_size=1, weight_deff=2.348)` | 1,029 effective instants for a bound at 98.75 %, times a design effect of up to 2.348; the draw measured 2.254 |
| clock starts | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | clock starts on the core games with the trigger and the start frame |
| shot clock resets | 507 | 507 | `plan(target=0.98, tolerance=0.02)` | shot-clock resets and no-resets on the core games with values and cause |
| hidden pinned instants | 423 | 423 | `half_width_plan(p=0.9, half_width=0.05, strata=3)` | a share near 0.90 known to 5 points per age band |
| display convention | 35 | 35 | `mean_plan(sd=3, half_width=1)` | a mean known to 1 frame if single counts scatter by 3 frames (assumed until the first 20 are counted) |

- **Strata.** clock situation: running whole seconds 0.35, stopped 0.2, start stop window 0.2, last minute tenths 0.15, after bug return 0.1; game role: core 0.25, light 0.583, light low availability 0.167; hidden age: age 1 2 s 0.334, age 3 5 s 0.333, age 6 10 s 0.333.
- **Pre-label.** Allowed. By: machine reading: the 1 fps clock map gives the shown value; the session finds the two tick frames by stepping the bug crop frame by frame. Never shown: a value reckoned by the system under test as truth for a visible frame; a play-by-play clock as truth for a time (it is to the second and late).
- **Seconds.** Mean 7.58 s per label. Work items: visible instants 2,416 x 8 s (assumed); clock starts 188 x 10 s (assumed); shot-clock resets 507 x 6 s (assumed); hidden instants 423 x 6 s (assumed).
- **Hours.** 7.44 h of active time.
- **Agreement.** reading: share of re-shown instants with the same reading (at least 0.995); time: share of re-shown tick frames and start frames within 2 frames (at least 0.95); class: Cohen's kappa of the start trigger and of the reset cause (at least 0.8).
- **Exists already.** no hand label. The 1 fps clock maps of 33 games are machine readings. Reusable: the clock maps, as pre-labels and as the frame of the draw (runs, stops, hidden stretches).

### GS-STA-02 Timing instants, play-by-play alignment and scorebug lag

Gate or phase G5; unit event; order 15; minimum schedule: yes; 1,058 labels; 2.28 h.

**One label.** One label is one video frame of an event whose true time is seen or heard: a rebound is secured, a free throw leaves the hand, a whistle starts, the ball is lost. Four tests read these frames. R-SY-02: the video time the system gives each play-by-play event. R-SY-14: how far each scorebug field runs behind the true event; here the label is the frame on which the bug field changes, found by a pixel difference and confirmed by him, paired with the true frame. R-PS-11: the shot clock at the release of a shot, a reading with its two tick frames as in GS-STA-01. R-VI-02: every jump of the game clock across a cut of the recording. R-VA-10 asks that this timing gold exists and that every latency figure cites it. A frame that another set marks is taken from that set and never marked twice.

**How many and why.** Cluster unit: possession: the 558 play-by-play events fall into about 372 possessions, 1.5 events per possession touched. Every other part has one item per event. Intra-cluster correlation 0.2 (assumed); design effect 1.1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| pbp events | 558 | 372 | `plan(target=0.98, tolerance=0.02, icc=0.2, cluster_size=1.5)` | 507 effective events, times 1.1 because a possession often gives two |
| score lag | 208 | 4 | `census(count_per_cluster=52, clusters=4)` | one per make of GS-STA-03, so that every make frame has its bug frame |
| game clock stop lag | 41 | 41 | `mean_plan(sd=0.324, half_width=0.1)` | a mean lag known to 0.1 s if single lags scatter as the ten measured makes did |
| shot clock reset lag | 41 | 41 | `mean_plan(sd=0.324, half_width=0.1)` | resets with the frame of the causing event (rim contact, change of control, whistle) and the frame the slot shows the new value |
| team foul lag | 43 | 43 | `mean_plan(sd=10, half_width=3)` | a mean lag known to 3 s: this counter trails by 7 s at the median and 25 s at the 90th percentile |
| timeout lag | 43 | 43 | `mean_plan(sd=10, half_width=3)` | timeouts with the whistle onset and the frame on which the timeouts-left count changes |
| shot clock at shot | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | the shot-clock reading and its two tick frames at the release frame of a shot |
| clock discontinuities | 59 | 59 | `zero_failure_plan(target=0.95)` | 59 confirmed jumps with none missed bound the miss share at 5 % |

- **Strata.** pbp event type: made field goal 0.174, missed field goal 0.211, free throw 0.127, rebound 0.247, foul 0.12, turnover 0.074, timeout 0.047; game: G01 0.334, G02 0.333, G03 0.333; bug at event: bug read within 2 s 0.8, bug hidden 0.2; bug field: score 0.553, game clock stop 0.109, shot clock reset 0.109, team fouls 0.1145, timeouts 0.1145.
- **Pre-label.** Allowed. By: machine readings only: the clock map places the clip of a play-by-play row; a pixel difference on the digit box proposes the bug-change frame; the 1 fps reading proposes the shot-clock value. Never shown: a play-by-play clock or wall clock as the time of an event; an event time from the system under test.
- **Seconds.** Mean 7.75 s per label. Work items: new event marks 361 x 12 s (assumed); score-change frames 208 x 5 s (assumed); clock-stop frames 41 x 6 s (assumed); shot-clock reset frames 41 x 12 s (assumed); team-foul count frames 43 x 6 s (assumed); timeout count frames 43 x 10 s (assumed); shot clock at the shot 65 x 8 s (assumed); clock discontinuities 59 x 15 s (assumed).
- **Hours.** 2.28 h of active time. hours split: gate parts 1.89, other parts 0.39 (other = shot clock at the shot (R-PS-11) and clock discontinuities (R-VI-02), which G5 does not read).
- **Agreement.** time: share of re-shown event frames within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); reading: share of re-shown bug-change frames and shot-clock readings that are the same (a frame to +-1) (at least 0.995); class: Cohen's kappa of the discontinuity kind (at least 0.8).
- **Exists already.** no hand label. Ten score lags were measured by the session on one game (W3 intake); the machine alignment of play-by-play to video exists for 34 recordings. Reusable: the clock maps and the alignment, to place clips; the ten measured lags as the pilot of the pixel-difference proposal.

### GS-STA-03 Make frames

Gate or phase G5; unit event; order 14; minimum schedule: yes; 273 labels; 0.95 h.

**One label.** One label is the make frame of one made basket: the first frame on which the centre of the ball is below the ring plane, found by stepping frames on a zoomed view of the rim, good to 1 frame. With it he keys what could be seen: the ball through the net, the net moving, both or neither, and whether the make was shown live on the main camera. That a basket was made, by whom and for how many points is the play-by-play; nobody labels it. Every made field goal of the four timing games is marked, and a sample of made free throws.

**How many and why.** Cluster unit: the made basket; two makes of one possession do not occur for field goals. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| field goal makes | 208 | 4 | `census(count_per_cluster=52, clusters=4)` | the row asks all makes; a census has no sampling error inside the games |
| free throw makes | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | made free throws, one per trip, drawn at random over the four timing games |

- **Strata.** game: G01 0.25, G02 0.25, G03 0.25, G17 0.25; make kind: jump shot 0.553, layup 0.309, dunk 0.113, tip 0.025; points: two 0.684, three 0.316; visibility: live on main camera 0.9, other 0.1.
- **Pre-label.** Allowed. By: session: cuts the clip from the scoring row and the clock map; nothing else. Never shown: a make frame from the detector under test; the bug score change as the make time (it trails by 1.5 to 2.6 s).
- **Seconds.** Mean 12.57 s per label. Work items: field-goal makes 208 x 14 s (assumed); free-throw makes 65 x 8 s (assumed).
- **Hours.** 0.95 h of active time. hours split: gate parts 0.95, other parts 0 (every part is read by G5 or by the live-state acceptance).
- **Agreement.** time: share of re-shown make frames within 2 frames of the first mark; the share within 1 frame beside it, which must reach 0.90 for the label to be "itself +-1 frame" (at least 0.95); class: Cohen's kappa of the cue seen and of the visibility class (at least 0.8).
- **Exists already.** no owner label. The session measured ten make frames on one game (W3 intake). Reusable: the play-by-play scoring rows as the list; the clock maps; the ten measured makes as a tool check, not as gold.

### GS-STA-04 Ball-control state, possessions and frontcourt status

Gate or phase G6; unit interval; order 16; minimum schedule: yes; 1,063 labels; 3.13 h.

**One label.** R-MD-02 asks the ball-control state on every frame. Nobody labels 400,000 frames, and inside one possession the frames stand or fall together. Truth is a list of CHANGES: the frame on which the state changes and the new state (one of six: one team's ball, the other team's ball, contested, in flight, inbound pending, dead). Contested means no team control by rule 4-9 Art. 4: a jump ball, and a rebound that is tapped or batted until a player secures it. A ball that is loose after control (a fumble, a deflected or muffed pass) is still the ball of the team that had it; the change carries the key loose_after_control. Between two changes every frame is known. 113 possessions of the core games are labelled in full this way, about five changes each. Four smaller parts ride on the same clips or on a still: the attributes of an inbound (side, court half, team), the frame a team gains frontcourt status with the clause that gave it, the basket a team attacks in a half, and the closely-guarded count of a hold.

**How many and why.** Cluster unit: possession: about five labelled changes each. Intra-cluster correlation 0.2 (assumed); design effect 1.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| possession intervals | 561 | 113 | `plan(target=0.9, tolerance=0.05, icc=0.2, cluster_size=5, weight_deff=1.06)` | 294 effective changes, times 1.8 for five changes per possession, times 1.06 for the weighting |
| crossings | 198 | 198 | `plan(target=0.95, tolerance=0.05)` | 188 are needed; 198 are drawn so that an excluded share of 5 % still leaves 188. A simple random sample per game: since 0.1.1 no possession is forced in, so every crossing has one weight |
| inbounds | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | inbound-pending intervals with side, court half and team |
| basket attacked | 30 | 15 | `census(count_per_cluster=2, clusters=15)` | a census of the coded gold games with a clock map (the three core games and the twelve clock games; the hold game and the source-tier replay have no clock map yet). A bound of 5 % would need 59 halves |
| closely guarded holds | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | holds under a close defender in the frontcourt, with start and end frame |

- **Strata.** possession kind: plain 0.6, scramble 0.4; game: G01 0.334, G02 0.333, G03 0.333; offense: msu 0.5, opponent 0.5; possession length: under 8 s 0.2, from 8 s 0.8; inbound place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2.
- **Pre-label.** Allowed. By: session: the play-by-play gives the order of the states of a possession (rebound, make, foul, turnover) and the clock map places them to a few seconds; the transition type is derived afterwards. Never shown: a control state from the tracker under test; the possession cut as the time of a change.
- **Seconds.** Mean 10.51 s per label. Work items: full possessions 113 x 56 s (published); crossings inside full possessions 98 x 8 s (assumed); other crossings 100 x 14 s (assumed); added inbounds 109 x 8 s (assumed); basket attacked 30 x 5 s (assumed); closely-guarded holds 86 x 20 s (assumed).
- **Hours.** 3.13 h of active time. hours split: gate parts 2.68, other parts 0.48 (other = the closely-guarded holds (R-SR-19, a Should row of P2)).
- **Agreement.** class: Cohen's kappa of the state per frame on the re-shown possessions, with the confusion table of the six states (at least 0.8); time: share of re-shown change, crossing and hold marks within 3 frames (0.1 s, half of what the rows allow) (at least 0.95); count: share of re-shown possessions with the same number of changes (at least 0.95).
- **Exists already.** no hand label. 4,456 possession cuts on 33 games come from the play-by-play. Reusable: the cuts as the sampling frame and as clip windows; the play-by-play order as the proposed order of states.

### GS-STA-05 Whistles, call latency and audio events

Gate or phase G7; unit event; order 18; minimum schedule: yes; 2,521 labels; 3.57 h.

**One label.** One label is the onset of one referee whistle, marked on a sound picture (spectrogram) of a dead-ball window with the sound playing, good to 0.03 s. A dead-ball window runs from 3 s before the game clock stops to the moment it starts again. Every window of the four timing games is looked at, so the list of whistles is complete inside them: that is what recall and precision need. The same look gives horn onsets with their kind and a flag for arena music. Three smaller parts: the contact frame and the signal frame of 86 calls (whistle latency), 125 single seconds keyed for crowd reaction, and 58 short commentary utterances typed out by hand.

**How many and why.** Cluster unit: the whistle (one item per event); for commentary the utterance of about 25 words. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| whistles | 280 | 4 | `census(count_per_cluster=70, clusters=4)` | recall and precision need the complete list inside the windows; the count per game is assumed and replaced by the count found |
| horns | 180 | 4 | `census(count_per_cluster=45, clusters=4)` | every horn inside the same windows, with its kind |
| music flags | 400 | 4 | `census(count_per_cluster=100, clusters=4)` | one flag per dead-ball window: arena music or announcer playing |
| call latency | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | calls with a visible contact or violation: contact frame, signal frame, calling official |
| crowd seconds | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | single seconds keyed for crowd reaction after listening to 5 s around them |
| commentary words | 1,450 | 58 | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=25, strata=2)` | 125 effective words per source, times 5.8 because the words of one utterance stand or fall together |

- **Strata.** game: G01 0.25, G02 0.25, G03 0.25, G17 0.25; call kind: personal foul no shots 0.4, shooting foul 0.35, offensive foul 0.1, violation 0.15; crowd second: after home score or block 0.5, other live 0.3, dead ball 0.2; commentary source: conference replay stream 0.5, tournament replay 0.5.
- **Pre-label.** Not allowed. By: nobody. The session cuts the windows from the clock map and draws the sound picture; it proposes no onset.
- **Seconds.** Mean 5.1 s per label. Work items: dead-ball windows 400 x 10 s (assumed); new whistle marks 155 x 4 s (assumed); horn marks 180 x 4 s (assumed); music flag 400 x 2 s (assumed); call latency 86 x 26 s (assumed); crowd seconds 125 x 8 s (assumed); commentary utterances 58 x 60 s (assumed).
- **Hours.** 3.57 h of active time. hours split: gate parts 1.9, other parts 1.67 (gate = windows, whistle marks and call latency. Other = horns, music, crowd and commentary (four Should rows of P2); the horn marks and the music key cost 0.42 h and are cheapest while the windows are open).
- **Agreement.** time: share of re-shown whistle and horn onsets within 0.03 s of the first mark (one frame; a third of the 0.1 s the row allows); call frames within 2 frames (at least 0.95); count: share of re-shown windows with the same number of whistles (at least 0.95); class: Cohen's kappa of sound kind, horn kind and music flag (at least 0.8).
- **Exists already.** none. Reusable: the clock maps (stopped stretches) and the play-by-play dead-ball rows as the window list; the whistle marks of GS-STA-02.

### GS-STA-06 Officials, signals and calls

Gate or phase P2; unit event; order 22; minimum schedule: no; 688 labels; 3.64 h.

**One label.** The item is one call: a whistle with the official who made it, his signal and the foul or violation behind it. 125 calls of the core games are labelled; 86 of them come from GS-STA-05 with contact frame, signal frame and calling official already set. Here he adds the contact mechanism, the signal code, whether contact is seen at all, and whether the play lay in the caller's primary area. Around the calls sit five small parts: the role of each official on 58 stills (lead, trail, centre) with a click on his feet, 106 rotations and post-foul switches, 63 signals that are not calls (three-point attempt, timeout, held ball), 35 block or charge calls with the defender's feet against the restricted-area arc, and the start of 125 visible counts.

**How many and why.** Cluster unit: the call; for roles the still with its three officials. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| role frames | 172 | 58 | `plan(target=0.9, tolerance=0.1, icc=0.5, cluster_size=3)` | officials on stills of the shared list, each with role and a click on his feet |
| rotations | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | rotations in live play and switches after a foul report, with kind and start frame |
| calls | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | calls with mechanism, calling official, contact-seen key and primary-area flag |
| signals | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | signals with their code; 62 of them are the signal of a call item |
| block charge calls | 35 | 35 | `mean_plan(sd=0.15, half_width=0.05)` | a mean arc distance error known to 0.05 m if single errors scatter by 0.15 m |
| official counts | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | visible counts of an official with kind and start frame |
| official distance | 43 | 43 | `mean_plan(sd=0.5, half_width=0.15)` | calls on which the caller's feet and the contact point are clicked on a frame with landmarks |
| contact seen | 100 | 100 | `half_width_plan(p=0.85, half_width=0.07)` | raw agreement known to 7 points, which is kappa to +-0.14 |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; call kind: personal foul no shots 0.4, shooting foul 0.35, offensive foul 0.1, violation 0.15; signal group: foul 0.5, violation 0.15, three point 0.2, timeout or held ball 0.15; rotation kind: live rotation 0.5, foul switch 0.5; count kind: throw in 0.5, backcourt 0.4, closely guarded 0.1.
- **Pre-label.** Not allowed. By: nobody for classes, frames and roles. The play-by-play gives the list of fouls and the player charged.
- **Seconds.** Mean 19.04 s per label. Work items: role stills 58 x 15 s (assumed); rotations and switches 106 x 30 s (assumed); call items from the whistle set 86 x 10 s (assumed); new call items 39 x 24 s (assumed); contact-seen key 125 x 2 s (assumed); primary-area flag 125 x 4 s (assumed); other signals 63 x 15 s (assumed); looking through fouls for block or charge 250 x 6 s (assumed); block or charge marks 35 x 45 s (assumed); caller distance clicks 43 x 20 s (assumed); count starts 125 x 13 s (assumed).
- **Hours.** 3.64 h of active time. hours split: gate parts 0, other parts 3.64 (no gate reads this set; it is not in the minimum schedule).
- **Agreement.** class: Cohen's kappa of mechanism, signal code, role and contact seen, each on the re-shown call items (at least 0.75); identity: share of re-shown calls with the same calling official (at least 1); time: share of re-shown rotation and count-start marks within 0.3 s (at least 0.9); point: median distance between two clicks of one official's feet, in metres on the floor (at most 0.1).
- **Exists already.** none. Reusable: the 86 call items of GS-STA-05; the landmarks of the shared stills; the play-by-play foul rows.

### GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays

Gate or phase P1; unit event; order 21; minimum schedule: no; 608 labels; 4.13 h.

**One label.** The item is one restart. For a free throw: who stands in which lane space and who leaves early, and for the routine the frame the shooter gets the ball, the release frame and his dribbles. For a throw-in: who gets the first pass, the frame the ball is at the thrower's disposal and the frame it leaves his hands, and for a frontcourt throw-in the formation and the spot. For a ball out of bounds: who touched it last, on which frame, why, and where it left the court. For a timeout: the set run and the defense shown on the next possession. For the opening tip: the two jumpers. Which restart follows which event, and after which timeout, is the play-by-play; side, court half and team of a throw-in are already in GS-STA-04.

**How many and why.** Cluster unit: the restart; one free throw per trip. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| ft formations | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | free throws with the player in every lane space and who leaves early |
| ft routines | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | free-throw attempts with receive frame, release frame and dribble count |
| throw in first pass | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | throw-ins of GS-STA-04 with the first-pass target |
| throw in counts | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | throw-ins with the at-disposal frame and the release frame |
| frontcourt throw ins | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | frontcourt throw-ins with formation and designated spot |
| after timeout possessions | 98 | 7 | `census(count_per_cluster=14, clusters=7)` | the policy plan asks 106; seven games hold about 98 |
| opening tips | 16 | 16 | `census(count_per_cluster=1, clusters=16)` | the coded gold games other than the hold game; all 16 have a play-by-play |
| oob plays | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | balls out of bounds with last toucher, touch frame and cause |
| exit points | 35 | 35 | `mean_plan(sd=0.3, half_width=0.1)` | out-of-bounds plays with the exit point and six landmarks clicked |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; free throw trip: two shots 0.6, one and one 0.2, and one 0.15, three shots or technical 0.05; throw in place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2; frontcourt throw in: baseline 0.4, sideline 0.6; timeout kind: team 0.383, media 0.617.
- **Pre-label.** Allowed. By: official record only: the play-by-play gives the list of free throws, timeouts and tips, the after-timeout flag and the ten players on the court as the pick list for every jersey number. Never shown: a set or formation name from the session (type right on 17 of 41 in the screens pilot); lineups as truth for who stands where.
- **Seconds.** Mean 24.431 s per label. Work items: free-throw lane spaces 65 x 40 s (assumed); free-throw routines 86 x 20 s (assumed); first-pass targets 65 x 8 s (assumed); throw-in counts 86 x 18 s (assumed); formations and spots 106 x 12 s (assumed); after-timeout possessions 98 x 45 s (assumed); opening tips 16 x 12 s (assumed); out-of-bounds plays 86 x 22 s (assumed); exit points 35 x 20 s (assumed).
- **Hours.** 4.13 h of active time. hours split: gate parts 0, other parts 4.18 (no gate reads this set; it is not in the minimum schedule. The after-timeout part alone is 1.23 h).
- **Agreement.** identity: share of re-shown items with the same player in every field (lane spaces, first-pass target, last toucher, jumpers) (at least 1); time: share of re-shown routine, count and touch marks within 2 frames (at least 0.9); class: Cohen's kappa of formation, spot, cause and set family (at least 0.75); point: median distance between two clicks of one exit point, in metres on the floor (at most 0.1).
- **Exists already.** none. The screens tool holds a start tag per possession cut (live, transition, baseline or sideline out of bounds), made from the play-by-play. Reusable: those tags as the list of frontcourt throw-ins; the inbounds of GS-STA-04; the clock starts of GS-STA-01; the whistles of GS-STA-05.

### GS-STA-08 Substitution times and lineups from video

Gate or phase G3; unit event; order 7; minimum schedule: yes; 259 labels; 2.03 h.

**One label.** One label is one substitution window: a dead ball in which the play-by-play logs at least one substitution. He marks the frame on which the first new player steps onto the court, reads the numbers of who came in and who went off, and keys whether the play-by-play rows are right. If the change is not shown (a replay or a cut break covers it), he reads the numbers of the new players at the first live picture after it. At the start of each half he confirms all ten players once. From then on the lineup of every possession is known by video, and the gap between the play-by-play time and the step-on frame is the lag the identity pack waits for.

**How many and why.** Cluster unit: the substitution window and the stint that follows it: a wrong lineup is wrong for every possession until the next change. Intra-cluster correlation 0.9 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| sub windows | 245 | 7 | `census(count_per_cluster=35, clusters=7)` | the lag share needs 215 shown windows; seven games hold about 245, of which about 196 are shown |
| period start lineups | 14 | 7 | `census(count_per_cluster=2, clusters=7)` | the ten players on the court at the start of each half |

- **Strata.** game: G01 0.143, G02 0.143, G03 0.143, G05 0.143, G06 0.143, G07 0.143, G17 0.142; visibility: shown 0.8, not shown 0.2; dead ball: timeout 0.35, free throws 0.3, other dead ball 0.35; players changed: one 0.4, two 0.3, three or more 0.3.
- **Pre-label.** Allowed. By: official record only: the play-by-play rows of the window (who in, who off, the clock second) are shown as the claim to check. Never shown: the play-by-play time as the time of the change; a lineup from the tracker under test.
- **Seconds.** Mean 28.22 s per label. Work items: windows shown 196 x 32 s (assumed); windows not shown 49 x 14 s (assumed); period starts 14 x 25 s (assumed).
- **Hours.** 2.03 h of active time. hours split: gate parts 2.03, other parts 0 (stage 1 (G01 and the replay) is 0.58 h and answers the lag question on its own).
- **Agreement.** identity: share of re-shown windows with the same players in and off (at least 1); time: share of re-shown step-on marks within 0.5 s (15 frames): the lag is read in seconds, so the 2-frame rule of the pack does not fit (at least 0.95).
- **Exists already.** none. Reusable: the play-by-play substitution rows and lineups as the claim; the clock maps to place each dead ball.

## 8. Tactics sets (phases P2 to P5 and the movement grammar)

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

Gate or phase P2; unit item; order 5; minimum schedule: no; 268 labels; 1.40 h.

**One label.** One item is one turnover candidate: a play-by-play turnover row, a caption hit, or an event the session found and he accepted. The label says what kind it is (live ball with a steal, live ball without a steal, dead ball, not a turnover), who is charged, who gets the steal, and apart from that who touched the ball first (deflector), who ended with it (recoverer) and who committed an offensive foul. It follows the official statistics rule and the final ruling. Gold v0 holds 202 such items on 11 games. For v1 the 40 items the session resolved alone are confirmed by him, the 25 exhibition items are redone in full, 137 stay as they are, and every turnover of the three core games is added (about 66). That turnovers and steals happened and to whom they are credited is the official record; no label repeats it.

**How many and why.** Cluster unit: the item (one event; the same event twice is one item, his rule 7). Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| gold v0 | 202 | 1 | `census(count_per_cluster=202, clusters=1)` | one fixed list; it is not a sample of turnovers |
| v0 reconfirm | 40 | 1 | `census(count_per_cluster=40, clusters=1)` | items of gold v0 decided by the session alone and never shown to him again, outside the exhibition; he labels them blind |
| v0 exhibition redo | 25 | 1 | `census(count_per_cluster=25, clusters=1)` | every item of the exhibition game: no play-by-play, 16 of 25 session-resolved, 9 marked not a turnover |
| core census | 66 | 3 | `census(count_per_cluster=22, clusters=3)` | 730 flagged items on 34 games are 21.5 per game |

- **Strata.** list: gold v0 0.754, core census 0.246; kind in v0: live steal 0.475, dead ball 0.431, not a turnover 0.074, other 0.02; half in v0: first half 0.589, second half 0.401, overtime 0.01.
- **Pre-label.** Not allowed. By: nobody yet. Every item is shown blind: the play-by-play gives the type and the two teams' lineups as pick lists, and no kind is proposed. The session rates every item blind beside him; when 30 items it rated 85 or more have been keyed by him and at least 27 of them agree, the kind may be proposed at 85 or more, never "not a turnover" (core protocol.pre_label_policy). Never shown: not a turnover: the session missed all four, so it never proposes it and never drops an item; charged player, steal credit, deflector, recoverer, offensive foul: no pilot measured them; any kind at confidence below 85; the session's resolution of a gold v0 item before he has keyed it: 30 of the 40 session-resolved items outside the exhibition were resolved at confidence 75 to 82, the band in which the pilot was right on 6 of 9.
- **Seconds.** Mean 18.74 s per label. Work items: label session-resolved items blind 40 x 42.7 s (measured); redo the exhibition items 25 x 60 s (assumed); census of the core games 66 x 27.5 s (measured).
- **Hours.** 1.40 h of active time.
- **Agreement.** class: Cohen's kappa of the kind on re-shown items, with raw agreement and the confusion table; owner against the session beside it (at least 0.75); identity: share of re-shown items with the same charged player and the same steal credit (at least 1).
- **Exists already.** 202 items on 11 games: 146 decided by him (101 first pass, 27 accepted proposals, 18 own second-pass labels), 56 by the session's resolution. Kinds: live steal 96, dead ball 87, not a turnover 15, other 4. Reusable: 137 items as they are, as test labels only. 40 after his confirmation. The 25 exhibition items are redone. By the pilot rates about 12 of the 56 session-resolved items are wrong.

### GS-TAC-02 Screens (atomic tags)

Gate or phase P3; unit possession; order 19; minimum schedule: no; 500 labels; 14.92 h.

**One label.** Every screen of a sampled possession as one atomic tag, in the owner's own tool and schema: family, type, screener, user, time, the user's read, the screener's action, the exit, the coverage. A combination (Spain, Ram, screen the screener as a set, a stagger, an elevator, a double or double drag) is derived from its atomic tags and is never the type of a tag: each of its screens gets its own single-screen type and the field combination names what it belongs to. The sampling unit is the possession and every screen in it is tagged, so a detector hit with no tag is a false positive and a possession marked "none" counts. A second pass adds a few attribute fields on 200 ball screens.

**How many and why.** Cluster unit: possession (every screen in it is tagged; two screens of one possession share the tracking and the defence). Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| ball screens | 300 | 5 | `census(count_per_cluster=60, clusters=5)` | the floor K04 names: 300 screens from 5 games |
| off ball screens | 200 | 5 | `census(count_per_cluster=40, clusters=5)` | off-ball screens of the same possessions; they come with the ball screens at 2 to 3 (20 of his first 50 tags) |
| detection recall | 128 | 64 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` | tagged ball screens the recall row of R-ST-02 needs |
| attribute pass | 200 | 5 | `census(count_per_cluster=40, clusters=5)` | the 200 the attribute rows name |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; possession start: live 0.7, trans 0.1, blob 0.1, slob 0.1; defense look: man 0.85, zone or press 0.15.
- **Pre-label.** Not allowed. By: nobody for the tag fields. The session cuts the clips, orders the possessions and proposes the start type from the play-by-play.
- **Seconds.** Mean 107.4 s per label. Work items: tagging pass 450 x 106 s (measured); attribute pass 200 x 30 s (assumed).
- **Hours.** 14.92 h of active time.
- **Agreement.** class: on re-shown possessions: share of screens found both times (same screener and user within 1.0 s); Cohen's kappa of family, type, action and coverage on the screens found both times; raw agreement and the confusion table beside each (at least 0.75); time: share of re-marked screen frames within 2 frames (attribute pass) (at least 0.9).
- **Exists already.** 50 tags on one game (MSU offense): 18 possessions tagged, 6 marked no screen; 20 off-ball, 18 on-ball, 12 hand-off. Two tags carry type values from before the atomic rule (a Ram and a screen-the-screener combination) and must be re-tagged as their atomic screens. Reusable: 48 tags as they are, as test labels only, if that game is G05; the coverage field of 23 of them holds a route (under, over) and needs the coverage added (OQ-GL-6).

### GS-TAC-03 Cuts and movement primitives

Gate or phase P3; unit event; order 24; minimum schedule: no; 1,793 labels; 6.56 h.

**One label.** One label is one off-ball movement of one attacker: the player, the kind (a cut or a relocation word of the cuts family), the frame he starts to go, the frame he arrives or stops, what set it off, and whether he changed direction hard. The sampling unit is a focal player in a possession: the tool marks one attacker and he tags every cut and relocation of that player from the start of the possession to its end. Because everything of the focal player is tagged, a detector hit on him with no tag is a false positive. Two cheap parts ride beside it: a two-second window of one player keyed with how he moves (forward run, slide, crossover run, backpedal), and later a blind audit of detector hits for the fifteen named cuts. Speed bands (jog, run, sprint) are not labelled: film gives no speed truth.

**How many and why.** Cluster unit: the focal player in one possession (his moves share the defence and the tracking of that possession). Intra-cluster correlation 0.2 (assumed); design effect 1.4.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| focal events | 501 | 167 | `census(count_per_cluster=3, clusters=167)` | the 500 primitives R-ST-01 names |
| cod cuts | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | tagged cuts with the hard-change flag |
| shared primitive marks | 42 | 167 | `census(count_per_cluster=0.25, clusters=167)` | assumed: one in four possessions holds one; counted on the first 40 |
| locomotion windows | 500 | 500 | `plan(target=0.8, tolerance=0.1, strata=4)` | 2 s windows of one marked player with one key |
| class hit audit | 750 | 15 | `census(count_per_cluster=50, clusters=15)` | the 50 per cut that R-ST-28 and the cuts family name |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; possession start: live 0.7, trans 0.1, blob 0.1, slob 0.1; focal position: guard 0.4, forward 0.4, center 0.2; locomotion phase: offense half court 0.25, defense half court 0.25, offense transition 0.25, defense transition 0.25.
- **Pre-label.** Not allowed. By: nobody for the kind and the frames. The session cuts the clips, draws and marks the focal player and offers the pick list. Never shown: the kind of a cut; an onset or end frame; the detector's class in the hit audit.
- **Seconds.** Mean 13.17 s per label. Work items: focal players 167 x 70 s (assumed); shared primitive marks 42 x 10 s (assumed); locomotion windows 500 x 5 s (assumed); hit audit 750 x 12 s (assumed).
- **Hours.** 6.56 h of active time.
- **Agreement.** class: on re-shown focal players: share of moves found both times (same player within 0.5 s); Cohen's kappa of the kind on those; kappa of the locomotion class and of the audit pick (at least 0.75); time: share of re-marked onset frames within 2 frames; the test itself matches at 0.5 s (at least 0.9).
- **Exists already.** none. The exit field of his off-ball screen tags (curl, fade, straight, reject) names the cut after a screen on 20 tags of one game. Reusable: the exit field of GS-TAC-02 as a cross-check of screen-exit cuts on shared possessions; nothing else exists.

### GS-TAC-04 Ball actions (passes, drives, shots, dribble moves)

Gate or phase P2; unit event; order 23; minimum schedule: no; 882 labels; 3.87 h.

**One label.** Three passes over film. (1) The chain pass: on 60 sampled chances he tags every pass (passer, receiver, role, height, hands, delivery, no-look) and on 144 chances every drive (driver, start frame, direction, side, hand, result), the number of ball reversals and the frame of the first paint touch. Because every pass and drive of a sampled chance is tagged, a detector hit with no tag is a false positive. (2) The shot pass: 270 shots from the play-by-play list, 135 jump shots and 135 layups or dunks, each with shot family, footwork or finish subtype and shooting hand. (3) The dribble pass: 100 touches with three or more dribbles, every move in them typed. Fakes and lobs are marked where he sees them; they are too rare to size. That a shot was taken, made or missed, by whom and for how many points is the play-by-play.

**How many and why.** Cluster unit: the chance for passes (three passes of one chance share the defence and the tracking); the shot, the drive and the touch elsewhere. Intra-cluster correlation 0.2 (assumed); design effect 1.4.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| passes | 175 | 59 | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=3)` | every pass of 60 chances with all pass fields |
| drives | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | assumed: 0.6 drives per chance, so 144 chances hold 86; counted on the first 40 and the scan is re-sized |
| drive direction | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | drives that the direction row needs |
| chance counts | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | chances with the reversal count |
| paint touch marks | 60 | 60 | `half_width_plan(p=0.8, half_width=0.1)` | chances with the frame of the first paint touch |
| jumpers | 135 | 135 | `plan(target=0.75, tolerance=0.1)` | jump shots with family, footwork and hand |
| finishes | 135 | 135 | `plan(target=0.75, tolerance=0.1)` | layups and dunks with family, subtype and hand |
| shooting hand players | 10 | 1 | `census(count_per_cluster=10, clusters=1)` | MSU players with 10 or more clear releases among the shot items |
| dribble moves | 149 | 100 | `plan(target=0.75, tolerance=0.1, icc=0.2, cluster_size=1.5)` | every move of 100 touches with three or more dribbles |
| fakes | 36 | 144 | `census(count_per_cluster=0.25, clusters=144)` | assumed: one fake in four chances; counted on the first 40 |
| lobs | 20 | 5 | `census(count_per_cluster=4, clusters=5)` | assumed: four per game |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; chance start: live 0.7, trans 0.1, blob 0.1, slob 0.1; shot kind: jump shot 0.5, layup or dunk 0.5; shot result: made 0.45, missed 0.55.
- **Pre-label.** Allowed. By: official record only: the play-by-play gives the shot list with shooter, result and the provider's shot word, and the ten players on the court as the pick list for every jersey number. Never shown: a pass role or a dribble-move type from the session (exact screen type was right on 17 of 41); the provider's shot word as the shot family: it is a sampling aid; a frame.
- **Seconds.** Mean 15.81 s per label. Work items: chain-pass chances watched 60 x 20 s (assumed); pass tags 175 x 12 s (assumed); drive-scan chances watched 84 x 20 s (assumed); drive tags 86 x 15 s (assumed); reversal counts 86 x 3 s (assumed); paint touch frames 60 x 8 s (assumed); shot items 270 x 14 s (assumed); dribble moves 149 x 15 s (assumed); fakes 36 x 20 s (assumed); lobs 20 x 10 s (assumed).
- **Hours.** 3.87 h of active time.
- **Agreement.** class: Cohen's kappa of pass role, shot family, footwork, finish subtype and dribble-move type on re-shown items, with the confusion tables; on re-shown chances the share of passes and drives found both times (at least 0.75); identity: share of re-shown passes and drives with the same players (at least 1); count: share of re-shown chances with the same reversal count (at least 0.9); time: share of re-marked drive, paint-touch and move frames within 2 frames (at least 0.9).
- **Exists already.** none. Reusable: the play-by-play shot rows as the shot list; the touch items of GS-VIS-08 (pass start, catch, dribble count, hand); the fully labelled possessions of GS-STA-04.

### GS-TAC-05 Footwork, contests, rebounds and hustle

Gate or phase P2; unit event; order 30; minimum schedule: no; 532 labels; 3.09 h.

**One label.** Five small parts, each riding on items another set has already opened. Contest: on 125 of the shot items of GS-TAC-04, whether the closest defender has a hand up and the contest class. Rebounds: 106 missed shots with who boxes out whom and whether the rebound is contested, 62 of them with the point where the ball is secured. Deflections: every deflection and loose-ball recovery seen in the 144 chances of the chain pass. Assists: 150 made baskets of home games with the pass that led to them, by a video rule fixed before the first one is keyed. Footwork: 125 touches that start a dribble from a hold, stepped frame by frame for stop type, pivot foot, first step and a lifted pivot. Steals, blocks and charges as credited are the official record.

**How many and why.** Cluster unit: the shot, the miss, the made basket, the touch: one item each. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| contest form | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | shot items with the hand-up flag and the contest class |
| rebound items | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | missed shots with box-out pairs and the contested flag |
| rebound landings | 62 | 62 | `mean_plan(sd=0.4, half_width=0.1)` | assumed spread of the error 0.4 m; a mean error known to 0.1 m |
| deflection marks | 26 | 144 | `census(count_per_cluster=0.18, clusters=144)` | assumed: 24 deflections per game over 135 possessions |
| assist audit | 150 | 3 | `census(count_per_cluster=50, clusters=3)` | the 150 per venue that R-DQ-17 names |
| footwork touches | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | touches that start a dribble from a hold |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; shot kind: jump shot 0.5, layup or dunk 0.5; miss kind: jump shot 0.7, layup or dunk 0.3; touch place: perimeter 0.6, post or lane 0.4.
- **Pre-label.** Allowed. By: official record only: the play-by-play lists the missed shots, the made baskets with the credited assist hidden, and the players on the court as the pick list. Never shown: the credited assist, block or steal beside the item (the row measures the gap to it); a foot, a frame or a contest class from the session.
- **Seconds.** Mean 20.93 s per label. Work items: contest keys 125 x 5 s (assumed); rebound items 106 x 15 s (assumed); landing points 62 x 30 s (assumed); deflection marks 26 x 10 s (assumed); assist audit 150 x 12 s (assumed); footwork touches 125 x 40 s (assumed).
- **Hours.** 3.09 h of active time.
- **Agreement.** class: Cohen's kappa of contest class, stop type, first-step kind and the three flags on re-shown items (at least 0.75); identity: share of re-shown items with the same box-out pairs, pivot foot and assist passer (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1).
- **Exists already.** none. Gold v0 holds a deflector on its live-ball items. Reusable: the deflector and recoverer fields of GS-TAC-01; the shot items of GS-TAC-04; the make clips of GS-STA-03; the touch items of GS-VIS-08.

### GS-TAC-06 Post touches, seals and post defense

Gate or phase P3; unit event; order 27; minimum schedule: no; 88 labels; 0.86 h.

**One label.** One item is one post action: a post touch (a catch with the back or the side to the basket near the lane) or a seal that got no pass. For the offense: who, the catch frame, whether he sealed before it and from which frame, and the kind in the words of the bigs family. For the defense: who guards him, the position at the catch (front, three-quarter, behind), whether a second defender doubles, from where and on what trigger, and when the post is fronted whether a weak-side helper covers the lob and whether a lob is thrown. Every post action of the possessions that the possession census (GS-TAC-08) flags is labelled, on five games. Roll, pop, slip, short roll and ghost are screener actions and are tagged in GS-TAC-02.

**How many and why.** Cluster unit: the post action (about one per flagged possession). Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| post items | 88 | 5 | `census(count_per_cluster=17.6, clusters=5)` | assumed: 0.13 post actions per possession, 135 possessions per game; counted when the census is done |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5.
- **Pre-label.** Not allowed. By: nobody. The session opens the flagged possessions and offers the pick lists. Never shown: the defense position; a double-team flag; a frame.
- **Seconds.** Mean 35 s per label. Work items: post actions 88 x 35 s (assumed).
- **Hours.** 0.86 h of active time.
- **Agreement.** class: Cohen's kappa of kind, defense position, double-team and fronted flag on re-shown items (at least 0.75); time: share of re-marked catch and seal frames within 2 frames (at least 0.9); identity: share of re-shown items with the same post player and defender (at least 1).
- **Exists already.** none. His 50 screen tags hold 32 screener actions on one game. Reusable: the action field of GS-TAC-02 for the screener labels of the bigs family; the post flag of the census of GS-TAC-08 as the list of possessions.

### GS-TAC-07 Matchups, help, switches and closeouts

Gate or phase P4; unit interval; order 26; minimum schedule: no; 873 labels; 3.83 h.

**One label.** Six parts. (1) Defender instants: the tool marks one defender at one instant of half-court play and shows 3 s around it. He keys whom the defender guards (or nobody, in a zone), what the defender is doing (on the ball, denying, in the gap, in help), how many passes his man is from the ball, and who protects the rim at that instant. Matchups are stored per second as intervals; an instant is one second of one such interval. (2) Pass reactions: on 125 passes of GS-VIS-08, who closes out and the frame he starts to move. (3) Switches: on 106 screens he tagged as switched, whether the switch was clean or late. (4) Tags: on 125 ball screens, whether a help defender tags the roller and who. (5) Shots: on 86 rim attempts the rim defender, on 106 jump shots whether the defender steps into the landing space, on 35 of them the landing point. (6) A focal defender in 59 possessions: every help action he makes, in the words of the defense family.

**How many and why.** Cluster unit: the possession for defender instants (two instants of one possession, different defenders, at least 5 s apart); one item per cluster elsewhere. Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| defender instants | 150 | 75 | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=2)` | one defender at one instant: man, role, passes away, rim protector |
| pass reactions | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | passes with the closer and his onset frame |
| switch timing | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | switched screens with clean or late |
| screen tags | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | ball screens with the tag flag and the tagger |
| rim attempts | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | layups and dunks with the rim defender |
| jump shot landings | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | jump shots with the encroachment flag |
| landing points | 35 | 35 | `mean_plan(sd=0.3, half_width=0.1)` | jump shots with the clicked landing point |
| focal defender events | 175 | 59 | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=3)` | every help action of the focal defender in 59 possessions |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; defense team: msu 0.5, opponent 0.5; defense look: man 0.85, zone or press 0.15; ball place: perimeter 0.6, post or drive 0.4.
- **Pre-label.** Not allowed. By: nobody. The tool draws and marks the defender and offers the five attackers on the court as the pick list (play-by-play lineups). Never shown: the guarded attacker; the nearest attacker shown as a hint: nearest is the naive rule the matchup model is tested against; an onset frame; clean or late.
- **Seconds.** Mean 15.79 s per label. Work items: defender instants 150 x 20 s (assumed); pass reactions 125 x 20 s (assumed); switch timing 106 x 10 s (assumed); screen tags 125 x 8 s (assumed); rim defender 86 x 6 s (assumed); landing flag 106 x 5 s (assumed); landing points 35 x 30 s (assumed); focal defenders 59 x 70 s (assumed).
- **Hours.** 3.83 h of active time.
- **Agreement.** class: Cohen's kappa of defender role, passes away, switch timing, the flags and the event kind on re-shown items, with raw agreement (at least 0.75); identity: share of re-shown instants with the same guarded attacker and rim protector; of re-shown items with the same closer, tagger and rim defender (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1).
- **Exists already.** none. 11 of the 44 coverage values in his first screen tags are switch. Reusable: the switch value and the ball screens of GS-TAC-02; the release frames of GS-VIS-08; the shot items of GS-TAC-04.

### GS-TAC-08 Scheme state per possession (the possession census)

Gate or phase P4; unit possession; order 20; minimum schedule: no; 675 labels; 3.62 h.

**One label.** Every possession of five games gets one quick look and a few keys: the defense it faces (man, zone with its shape, press with its depth and shape, a junk defense), and whether the scheme changes inside the possession. Between two labelled changes the scheme of every second is known, so this is the scheme state per second without anybody labelling seconds. A press possession also gets the frames the press starts and ends, contain or trap, and what it falls back into. Smaller parts ride on it: the pick-up point class on 106 possessions and its clicked point on 43, and four MSU defensive principles on 106 MSU defensive possessions. Three more keys are set in the same look and cost nothing: break-like, post action seen, lob seen. They are not labels of a test; they tell GS-TAC-09, GS-TAC-06 and GS-TAC-04 where to look.

**How many and why.** Cluster unit: the possession; the game for the count of false changes. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| possession census | 675 | 5 | `census(count_per_cluster=135, clusters=5)` | 4,456 possession cuts on 33 games: 135 per game, median 134 |
| scheme changes | 20 | 5 | `census(count_per_cluster=4, clusters=5)` | assumed: four per game; no count exists |
| press possessions | 40 | 5 | `census(count_per_cluster=8, clusters=5)` | assumed: eight per game; it depends on the opponents drawn |
| pickup class | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | possessions with the pick-up class |
| pickup points | 43 | 43 | `mean_plan(sd=1, half_width=0.3)` | assumed spread of the error 1.0 m; a mean error known to 0.3 m |
| msu principle checks | 106 | 106 | `plan(target=0.85, tolerance=0.1)` | MSU defensive possessions with the four principle keys |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; defense team: msu 0.5, opponent 0.5.
- **Pre-label.** Allowed. By: official record only: the play-by-play gives the possession list, the teams and the start type. Never shown: a scheme, a shape or a press name from the session; a default value that he could accept without looking.
- **Seconds.** Mean 19.31 s per label. Work items: census look 675 x 12 s (assumed); scheme changes 20 x 15 s (assumed); press possessions 40 x 20 s (assumed); pick-up class 106 x 4 s (assumed); pick-up points 43 x 30 s (assumed); MSU principles 106 x 20 s (assumed).
- **Hours.** 3.62 h of active time.
- **Agreement.** class: Cohen's kappa of scheme, shape, press policy, pick-up class and the four principle keys on re-shown rows, with raw agreement (at least 0.75); time: share of re-marked change and press frames within 2 frames; the test matches at 2 s (at least 0.9); point: median distance between two clicks of one pick-up point, in metres on the floor (at most 0.1).
- **Exists already.** none. The screens tool holds a start tag per possession cut, made from the play-by-play. Reusable: the 4,456 possession cuts as the rows of the census; nothing else exists.

### GS-TAC-09 Transition phases, numbers and roles

Gate or phase P2; unit possession; order 25; minimum schedule: no; 312 labels; 4.19 h.

**One label.** One item is one live change of possession: a defensive rebound, a steal, a blocked shot recovered, or a quick inbound after a made basket. Every item gets the frame the new team secures the ball, the class (primary break, early offense, half court), the numbers at the secure moment and whether a numbers advantage was there and was used. An item that is a break gets the full record: where it ends and why, six phase frames, who fills which lane, the numbers at one more second, and for the defense who stops the ball, who is last back, who protects the rim, when it is set, and for two defenders the frame they are back and whether they started late. Two small parts: at 64 of the missed shots that start an item, whether two of the shooting team's players crash or retreat; and every break stopped by a foul, with the clear-path flag.

**How many and why.** Cluster unit: the change of possession. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| changes | 172 | 172 | `plan(target=0.9, tolerance=0.1, strata=2)` | live changes of possession with secure frame, class, numbers and opportunity |
| breaks | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | the items he keys primary or early, with end, phases, roles and defense |
| numbers seconds | 129 | 65 | `plan(target=0.9, tolerance=0.1, icc=0.5, cluster_size=2)` | seconds of a break with the two counts |
| getback defenders | 150 | 75 | `plan(target=0.8, tolerance=0.1, icc=0.2, cluster_size=2)` | defenders of a break with the get-back frame and the late flag |
| crash retreat | 128 | 64 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` | attackers at the release of a missed shot |
| foul stopped breaks | 12 | 5 | `census(count_per_cluster=2.4, clusters=5)` | assumed: two or three per game |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; break stratum: break like 0.5, other 0.5; start type: defensive rebound 0.6, steal or live turnover 0.3, made basket quick inbound 0.1; offense team: msu 0.5, opponent 0.5.
- **Pre-label.** Allowed. By: official record only: the play-by-play gives the list of rebounds, steals and blocks, the start type, the players on the court and the foul that stops a break. Never shown: the stratum (break-like or other) shown as a class; a role or a lane from the session; a secure frame from the play-by-play clock: it is late and to the second.
- **Seconds.** Mean 48.33 s per label. Work items: changes that are not breaks 86 x 25 s (assumed); breaks 86 x 140 s (assumed); crash or retreat 64 x 12 s (assumed); foul-stopped breaks 12 x 10 s (assumed).
- **Hours.** 4.19 h of active time.
- **Agreement.** class: Cohen's kappa of the class, the opportunity flag, the late flag and the crash decision on re-shown items, with the confusion tables (at least 0.75); time: share of re-marked secure, end and phase frames within 2 frames (at least 0.9); identity: share of re-shown breaks with the same players in every role and defensive pick (at least 1); count: share of re-shown seconds with the same two counts (at least 0.9).
- **Exists already.** none. The screens tool marks possessions that start in transition from the play-by-play. Reusable: the play-by-play rebound, steal and block rows as the list; the steal items of GS-TAC-01 on the core games; the crossings of GS-STA-04.

### GS-TAC-10 Sets, alignments and systems

Gate or phase P3; unit chance; order 28; minimum schedule: no; 269 labels; 2.76 h.

**One label.** One label is one MSU half-court chance with the name of what was run: the set family from the template list, or motion, continuity, isolation, scramble, or another named set written out; the alignment the five are in when the handler slows; and for a continuity or a rule-based offense the system and how many cycles it ran. A chance with a named set also gets its phase boundaries as frames. Chances against a zone or a press get their events tagged. He labels as a coach watching film would, with public coaching names. Combinations of screens (Spain, Ram, screen the screener) are not typed here when his atomic screen tags already give them: the tool derives them and shows a conflict if his family label disagrees.

**How many and why.** Cluster unit: the chance. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| set chances | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | MSU half-court chances with family, alignment and system |
| phase boundaries | 104 | 52 | `plan(target=0.9, tolerance=0.1, icc=0.2, cluster_size=2)` | phase-start frames of chances with a named set |
| zone press chances | 40 | 5 | `census(count_per_cluster=8, clusters=5)` | assumed: eight per game; the census of GS-TAC-08 gives the list |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; chance start: live 0.7, after timeout 0.1, blob 0.1, slob 0.1; defense look: man 0.85, zone or press 0.15.
- **Pre-label.** Not allowed. By: nobody. The session opens the chance, shows his own screen tags of it and the combinations they derive. Never shown: a set family, an alignment or a system from the session; the template the matcher scored highest.
- **Seconds.** Mean 36.92 s per label. Work items: set chances 125 x 60 s (assumed); phase boundaries 104 x 8 s (assumed); zone and press chances 40 x 40 s (assumed).
- **Hours.** 2.76 h of active time.
- **Agreement.** class: Cohen's kappa of set family, alignment and system on re-shown chances, with the confusion table; his family label against the combinations derived from his own screen tags (at least 0.75); time: share of re-marked phase frames within 2 frames; the test matches at 0.5 s (at least 0.9).
- **Exists already.** none. The screens tool has a free-text set call per possession; two of his 50 tags carried a combination name (a Ram and a screen the screener) from before the atomic rule. Reusable: his atomic screen tags as the check of every family that is a combination of screens; the 98 after-timeout items of GS-STA-07.

### GS-TAC-11 How a chance starts (advance, first pass, first action, matchups)

Gate or phase P3; unit chance; order 29; minimum schedule: no; 184 labels; 2.70 h.

**One label.** One label is the start record of one chance, filled while he watches it once or twice: who brings the ball up and how, where and when it crosses half court, the first pass (passer, receiver, type), the first dribble after the first frontcourt catch (who, direction, hand, which way the defender forces him), the first action (type, side, frame), the sides the ball visits in order, how many passes and touches, and for a chance that ends in a shot how often the shooter's defender changed and why. On 43 chances he also taps the path of the ball through the court regions, and on 31 the five matchups at the start. Mismatches are marked where he sees one, and on the switches of GS-TAC-07 that leave one.

**How many and why.** Cluster unit: the chance. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| chance starts | 115 | 5 | `census(count_per_cluster=23, clusters=5)` | sized so that 86 of them end in a shot |
| shot chances | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | chances that end in a shot, with the count of defender changes |
| first pass | 65 | 65 | `plan(target=0.95, tolerance=0.1)` | chances the passer-and-receiver row needs |
| spot path visits | 170 | 43 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=4)` | spot visits of the ball on 43 chances |
| initial matchups | 155 | 31 | `plan(target=0.9, tolerance=0.1, icc=0.2, cluster_size=5)` | defender and attacker pairs at the start of 31 chances |
| mismatches | 69 | 5 | `census(count_per_cluster=13.8, clusters=5)` | assumed: one chance in seven holds one (16 of 115), and half of the 106 switches of GS-TAC-07 leave one (53) |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; chance start: live 0.7, trans 0.1, blob 0.1, slob 0.1.
- **Pre-label.** Allowed. By: official record and his own earlier labels only: the play-by-play lineups as pick lists, the public roster for the mismatch rule, his pass tags of GS-TAC-04 for the first pass and the counts. Never shown: a first-action type or a pass type from the session; the matchups at the start: nearest-defender guesses would pull his label; a mismatch flag from the session.
- **Seconds.** Mean 52.85 s per label. Work items: chances shared with the chain pass 60 x 55 s (assumed); other chances 55 x 75 s (assumed); spot paths 43 x 15 s (assumed); matchups at the start 31 x 20 s (assumed); mismatches 69 x 15 s (assumed).
- **Hours.** 2.70 h of active time.
- **Agreement.** class: Cohen's kappa of first-pass type, first-action type, dribble direction, mismatch cause and correction on re-shown chances (at least 0.75); identity: share of re-shown chances with the same players in every field (at least 1); count: share of re-shown chances with the same pass, touch and change counts (at least 0.9); time: share of re-marked crossing, first-action and mismatch frames within 2 frames (at least 0.9).
- **Exists already.** none. The screens tool holds a start tag per possession cut (live, transition, baseline or sideline out of bounds). Reusable: those start tags as the stratum; the pass tags of GS-TAC-04; the crossings of GS-STA-04; the census rows of GS-TAC-08.

### GS-TAC-12 Named-spot checks on film

Gate or phase baseline 1; unit event; order 4; minimum schedule: yes; 293 labels; 1.24 h.

**One label.** Three checks of the named-spot dictionary against film. (1) On 86 shots: the court region of the shooter's last floor contact before the release and the side, as he sees it. The play-by-play coordinate of the same shot must land in the same region. (2) Twelve of those shots are corner threes, three for each team in each half: their side on film against the sign of the provider's x. (3) On the 86 drives of GS-TAC-04: every lift, drift, shake and fill by another attacker and the low man's rotation, each with the frame it starts, so that the timing windows of the dictionary can be compared with what players do. Capture radii and band edges are fitted to tracked positions, not to labels, and are not in this set.

**How many and why.** Cluster unit: the shot; the drive for the responses. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| shot spots | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | shots with the region and side he sees |
| corner three sides | 12 | 4 | `census(count_per_cluster=3, clusters=4)` | the "about 10" of the named-spots page, made 12 so that each team and half has three |
| drive responses | 207 | 86 | `census(count_per_cluster=2.4, clusters=86)` | assumed: 2.4 per drive; about 35 per word, which fixes a mean time to 0.1 s at a spread of 0.3 s |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; half: first half 0.5, second half 0.5; team: msu 0.5, opponent 0.5; shot range: three pointer 0.65, other 0.35.
- **Pre-label.** Not allowed. By: nobody. The session opens the shot item and hides the play-by-play coordinate; it opens each drive with the pick list of the four other attackers. Never shown: the play-by-play coordinate or its region beside the shot; a relocation word from the session.
- **Seconds.** Mean 15.263 s per label. Work items: shot spots 86 x 12 s (assumed); drives watched for responses 86 x 40 s (assumed).
- **Hours.** 1.24 h of active time. hours first step: 0.29 h (step 1, the shot spots alone (86 x 12 s): what order 4 means. The drive responses (0.96 h) wait for the drives of GS-TAC-04, order 23).
- **Agreement.** class: Cohen's kappa of the region and of the response word on re-shown items (at least 0.75); time: share of re-marked response frames within 2 frames (at least 0.9).
- **Exists already.** the CBBD sign check on 4 exhibition makes. Reusable: the drive items of GS-TAC-04 for the second step.

### GS-TAC-13 Rated decisions and doubled timing marks

Gate or phase P5; unit event; order 31; minimum schedule: no; 385 labels; 2.38 h.

**One label.** Four parts. (1) Rated decisions: on 135 touches he says whether the player had a clearly better option than the one he took, and which. The test reads only the sign. (2) Catch to action: the catch frame and the frame of the first action on 125 touches, marked a second time, blind, at least a week after the first marks of GS-VIS-08. (3) Reaction onsets: the same second mark for the 125 onset frames of GS-TAC-07, with a key for a defender who moved before the pass left the hand. The timing rows ask 80 to 100 ms, which is two to three frames; one mark is good to one frame, so the rows cannot be read until each time has two marks. (4) Fifty runs of a player between two court lines, with the two crossing frames: a known distance to check metres covered.

**How many and why.** Cluster unit: the touch, the pass, the run: one item each. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| rated decisions | 135 | 135 | `plan(target=0.75, tolerance=0.1)` | touches with his rating of the option taken |
| catch to action | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | touches with the second marks of catch and first action |
| reaction onsets | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | pass reactions with the second mark of the onset |
| pre moved onsets | 25 | 125 | `census(count_per_cluster=0.2, clusters=125)` | assumed: one reaction in five |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; pressure: defender within 2 m 0.5, defender beyond 2 m 0.5; touch end: pass 0.6, shot 0.25, drive or other 0.15.
- **Pre-label.** Not allowed. By: nobody. The first marks are hidden when he makes the second; the tool draws the items. Never shown: the first mark of any frame; the stored decision value or its sign; the stored latency.
- **Seconds.** Mean 22.52 s per label. Work items: rated decisions 135 x 30 s (assumed); catch and first-action marks 125 x 16 s (assumed); onset marks 125 x 20 s (assumed).
- **Hours.** 2.38 h of active time.
- **Agreement.** time: share of first and second marks of one frame within 2 frames, per frame type (catch, first action, onset, crossing) (at least 0.9); class: Cohen's kappa of the better-option rating on 60 re-shown touches; owner against the session beside it (at least 0.75).
- **Exists already.** none. Reusable: the first marks of GS-VIS-08 (catch, release) and of GS-TAC-07 (onset); the painted distances of config/named_spots.yaml.

### GS-TAC-14 Coach reactions, conduct gestures, bench counts

Gate or phase P5; unit clip; order 32; minimum schedule: no; 265 labels; 0.98 h.

**One label.** Three kinds of clip. A coach clip is a few seconds in which the broadcast shows a head coach; he keys what the coach does (seated, standing, gesturing, talking to an official). A conduct clip is a dead-ball window after a whistle or a basket; he keys the gesture of a player if there is one (complaint to an official, standing over an opponent, pointing, calling to the crowd, celebration), who makes it and at whom. A bench still is one wide view of a bench; he counts the people by role. The coach is known by where he stands and the player by his number; no face is used, stored or matched.

**How many and why.** Cluster unit: the clip. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| coach clips | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | clips that show a head coach |
| conduct clips | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | dead-ball windows keyed for a player gesture |
| player technicals | 3 | 6 | `census(count_per_cluster=0.5, clusters=6)` | assumed: one in two games |
| bench counts | 12 | 6 | `census(count_per_cluster=2, clusters=6)` | one count per bench and game |

- **Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; coach team: msu 0.5, opponent 0.5; window after: foul or violation 0.5, made basket 0.3, timeout or period end 0.2.
- **Pre-label.** Allowed. By: official record and his own earlier labels only: the play-by-play technical fouls, the camera-view keys of GS-VIS-11 and the dead-ball windows of GS-STA-05 as the lists. Never shown: a reaction or gesture class from the session; any identification of a person by the face.
- **Seconds.** Mean 13.32 s per label. Work items: coach clips 125 x 10 s (assumed); conduct clips 125 x 12 s (assumed); technical fouls 3 x 20 s (assumed); bench counts 12 x 60 s (assumed).
- **Hours.** 0.98 h of active time.
- **Agreement.** class: Cohen's kappa of the coach reaction and of the gesture on re-shown clips, with raw agreement (at least 0.75); count: share of re-counted benches with every role count within 1 (at least 0.9).
- **Exists already.** none. Reusable: the camera-view keys of GS-VIS-11; the dead-ball windows of GS-STA-05.

## 9. Quality control

**Who is compared with whom.**

- **self agreement.** The owner against himself: the same item shown again blind after at least 7 days.
- **owner vs session.** The owner against the session's blind label of the same item, made before the session sees his. Reported per label type; it is the figure that opens or closes pre-labelling.
- **honest name.** Neither is the inter-rater reliability of two experts. R-HR-10 and R-HR-14 are met in this form only (OQ-GL-7).

**Double labelling.**

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `session_blind_share` | 1 | share | the session labels every item of a set blind where a guide chapter exists, on every game except the hold game; it costs none of the owner's time and gives the largest agreement sample | definition: bounded by the session cost per item (protocol.pre_label_policy.cost) |
| `session_blind_share_hold_game` | 0 | share | the sessions that build and tune the pipeline are the same model family as the labelling session. "Unseen" means unseen by whoever tunes, so no session labels, reviews or cuts by eye a frame of G04 | decision: OD-GL-6 (games never used to choose a model); core versioning.hold_game |

**Blind re-show.** A label type is one chapter of the guide, not one set: two sets that share a chapter (shot items, touch items, call items) share one re-show floor. The budget counts the floor per set, which is the upper value; the per-chapter count is made when the guide chapters exist (OQ-GL-13).

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `share` | 0.05 | share | R-HR-06: 5 % of past items are shown again blind | requirement: R-HR-06 |
| `min_items` | 60 | items | the re-show of a label type is at least this large (the whole set if it is smaller) | calc: power.n_zero_failures(0.95) = 59 - the fewest re-shows at which zero disagreements bound self-agreement at 95 %; 5 % of 200 items is 10 |
| `min_gap_days` | 7 | days | long enough that he does not remember the item | assumed: one weekly session lies between the two labels |
| `self_agreement_min` | 0.95 | share | below this the label type is paused until the guide is fixed | requirement: R-HR-06 (proposal) |

**Agreement per kind of label.**

| Kind | Statistic | Threshold |
|---|---|---|
| class | Cohen's kappa (two raters) or Krippendorff's alpha (missing data), with raw agreement and the confusion table | 0.8 for gate labels, 0.75 elsewhere |
| time | share of pairs within the frame tolerance | 0.95 for gate labels, 0.9 elsewhere |
| time coarse | share of pairs within one third of the time tolerance of the row the label serves (state changes read to 0.2 s, rotations to 1.0 s, substitution step-on times in seconds) | 0.95 for gate labels, 0.9 elsewhere |
| angle | Cohen's kappa on 45-degree sectors of the two arrows, with the median absolute difference in degrees printed beside it | 0.8 for gate labels, 0.75 elsewhere |
| point | median distance between the two labels in metres | at most 0.1 m |
| box | share of pairs with intersection over union at or above 0.7 | 0.95 for gate labels, 0.9 elsewhere |
| identity | share of pairs with the same player | 1 for gate labels, 1 elsewhere |
| reading | share of pairs with the same reading | 0.995 for gate labels, 0.98 elsewhere |
| count | share of pairs with the same count | 0.95 for gate labels, 0.9 elsewhere |

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `kappa_min_gate` | 0.8 | kappa | labels that a gate reads | published: McHugh 2012 (below 0.80 is not strong agreement) and Krippendorff (rely on alpha >= 0.800); research C.4 |
| `kappa_min_class` | 0.75 | kappa | labels of class rows outside the gates (sets, coverages) | requirement: R-HR-10 (proposal). The 0.6 of R-RF-14 and of the defense grammar is below this and is proposed to rise (OQ-GL-7) |
| `shared_items_min` | 100 | items | fewest shared items for a kappa that is reported as a number | calc: 1.96 x sqrt(po (1 - po) / n) / (1 - pe) = 0.14 at n 100, po 0.85, pe 0.5; 0.20 at the 50 of R-HR-14 |
| `point_agreement_max_m` | 0.1 | m | two clicks of one floor landmark; a third of the 0.30 m the mapping gate allows | assumed: statistics.label_error_share_of_allowed applied to R-CG-03 |
| `time_tolerance_frames` | 2 | frames | two marks of one event; the hand label itself must be +-1 frame | decision: K07 (make frame +-2 frames; hand label +-1 frame, R-MB-04) |

**Adjudication.**

- A disagreement between a label and its re-show: he sees both, unmarked and in random order, with the rule of the guide beside them, and decides. The decision is the gold label; both earlier labels stay in the history.
- If the guide has no rule for the case, the guide gets the edge case and a new version, and every gold item of that class labelled under the old version is queued again.
- A disagreement between his label and the session's blind label is shown to him once as "look again". His answer stands; the session's label never wins.
- A label type whose self-agreement falls below self_agreement_min is paused (R-HR-06): no new item of that type counts until the guide is fixed and the re-show passes.

**Consistency checks the session runs on every batch.**

| Id | Name | Check | Sets that use it |
|---|---|---|---|
| CC-01 | five per team | never more than five players of one team on the court in one frame; exactly five when all ten are in view | 9 |
| CC-02 | one ball | at most one ball box per frame and one holder per instant | 2 |
| CC-03 | numbers on the roster | every jersey number and every player id is on the roster of that team and game, and on the court by the play-by-play lineup at that time (substitution windows allow both players) | 23 |
| CC-04 | one place per player | no player id on two boxes of one frame; no track that holds two ids | 4 |
| CC-05 | clock monotone | the game clock never rises inside a period and never moves while marked stopped; the shot clock is at most 30 and resets only to 30 or 20 | 2 |
| CC-06 | ticks one second apart | while the clock runs, tick frames are one second apart to +-1 frame at the file's frame rate | 2 |
| CC-07 | legal transitions | every labelled change of state is a transition of config/state_machine.yaml from the state before it | 7 |
| CC-08 | named-spot membership | a point labelled with a spot lies inside that spot of config/named_spots.yaml; a floor point lies on its landmark to quality_control point agreement | 7 |
| CC-09 | event order | release before make, pass start before catch, screen set before its use, start before end; every time lies inside its clip window | 24 |
| CC-10 | official counts | per game and team, labelled makes, fouls, turnovers and substitutions equal the box score and play-by-play; a difference is listed, never forced | 15 |
| CC-11 | no duplicates | the same event twice is one item (his rule 7); two tags of one screen within 1.0 s with the same screener and user are flagged | 13 |
| CC-12 | live main camera only | no label lies inside a replay, slow-motion or non-main-camera segment unless the set says so | 30 |

**What happens to a label that fails.**

- A label that fails a check is quarantined: it is not gold and no test reads it.
- It returns to the owner with the failed check. A corrected label is a new row; the old one stays in the history.
- An item he cannot decide is marked unsure and excluded. Excluded items are counted per stratum in the exclusion report.
- A stratum that loses more than excluded_share_max of its items is marked incomplete, and its number is reported without a pass or fail.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `excluded_share_max` | 0.05 | share | largest share of a stratum that may be excluded before its number loses its verdict | assumed: his first turnover pass marked 10 of 195 unsure (5 %) and resolved them in the second pass |

**The limit of re-shows.** Re-shows alone cannot bound the label error of a 99.5 % gate: 1,796 re-shows with zero disagreements would be needed for 0.17 % (power.n_zero_failures(1 - 0.005 / 3)). For such sets the bound comes from independent sources that must agree (owner, machine reading, consistency check), and every item on which they differ is re-shown.

## 10. Protocol and tools

**Labellers.**

- **owner.** Aldemir. The only source of gold. He labels, or confirms or corrects every pre-label (R-HR-12).
- **session.** Claude. Cuts clips, pre-labels where the table below allows it, runs the consistency checks, keeps the counts. Its labels are stored apart and are never gold by themselves (R-HR-16).
- **second human.** None. MSU staff are excluded for now (OD-GL-4). Rows that ask for a coach, an analyst or a referee expert are labelled by the owner alone and say so.

**The flow (R-HR-12).**

| Step | Who | What |
|---|---|---|
| 1 | session | The sampler writes the manifest of the set (items, strata, inclusion probabilities, seed) and its hash. The manifest is frozen before any label is made. |
| 2 | session | Pre-labels, only for label types the pre_label_policy allows. A pre-label is stored with source session_unconfirmed and never overwrites an owner label. On the hold game the session makes none. |
| 3 | owner | Confirms or corrects every item in the review tool. An item he skips stays out of gold and is counted per stratum. |
| 4 | session | Runs the consistency checks. A failed item goes back to the head of his queue with the failed check named. |
| 5 | owner | Blind re-show of past items, at least 7 days after the first label; adjudication of every disagreement. |
| 6 | session | Agreement report per label type, exclusion report per stratum, then the freeze (versioning). |

**Fields stored with every label.** `set_id`, `set_version`, `item_id`, `game_code`, `labeller`, `labelled_at`, `tool_version`, `guide_version`, `model_version`, `source`, `confirmed_by`, `confirmed_at`, `status`, `inclusion_probability`, `stratum`, `seconds_spent`. R-HR-05 asks who, when, model version and tool version; R-HR-15 the guide version; R-HR-16 and views:ACC-VW-B1 the labeller and the confirmation. seconds_spent is new: it is what makes the next budget a measurement.

**Pre-labelling: what is allowed and what is not.** A pre-label is shown to the owner only for a label type on which the session was measured, blind, against his own labels on at least prelabel_min_pilot_items items and at or above prelabel_min_accuracy. Below either the item is shown without a guess, and the session's guess is used afterwards as a completeness check only. Every pre-labelled item still needs his confirmation. Each row of measured carries the pilot as numbers (pilot_items, right, opens) and the lint holds opens to the two params.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `prelabel_min_accuracy` | 0.9 | share | below this a prefilled guess costs more corrections than it saves and pulls the label toward the guess. It is the observed share on the pilot; the one-sided lower bound is printed beside it | assumed: at 21 of 22 (0.95) his turnover passes went faster with proposals; at 6 of 9 they did not. Replaced when seconds_spent is logged with and without pre-labels |
| `prelabel_min_pilot_items` | 30 | items | a blind pilot smaller than this cannot open pre-labelling for a label type | published: McHugh 2012 asks at least 30 comparisons for an agreement figure (research C.4) |

| Label type | Pilot | Result | Verdict |
|---|---|---|---|
| turnover kind | 36 items, 11 Nov 2026 | right on 21 of 22 at confidence 85 or more, 6 of 9 at 70-84, 0 of 5 below 70; all 4 "not a turnover" cases missed | closed. The band that would open (confidence 85 or more) holds 22 items, below the floor of 30; the one-sided 95 % lower bound of 21 of 22 is 0.82. Every turnover item is shown blind. The first 8 census items the session rates 85 or more complete the pilot: it opens at 30 items if at least 27 are right, and then only at confidence 85 or more, never for "not a turnover" |
| screen tags | 24 possessions with 50 owner tags, 11 Nov 2026; first pilot 7 Nov (recall 0.24-0.47) | 82 % of his screens found, 67 % of the session's tags matched one of his; family 37 of 41, screener and user about 90 %, exact type 17 of 41, screener action 14 of 32, coverage 20 of 41; confidence did not predict type correctness | no pre-fill of any tag field. The session's tags are used after he has tagged a possession, as a "look again" list |
| clock readings (1 fps OCR) | 33 games, live-state pack | reject share 1.7 % pooled over 44.6 h of readings at 1 per second; ticks consistent on 99.83 % of read seconds | pre-label allowed; it is a machine reading, not a session judgement |
| everything else | none | not measured | a blind pilot of at least 30 items against his labels comes first; until then no pre-fill |

Session `cost`: 72 s per item (session time per turnover item (about 15 thousand tokens); the budget counts it, because it sets how many items can be prepared per week; measured: pilot log of 11 Nov 2026 (1.2 min per item)).

**Review windows (R-HR-02).**

| Item | Before (s) | After (s) | Note |
|---|---|---|---|
| shot | 3 | 2 |  |
| ball screen | 4 | 3 |  |
| foul | 3 | 3 |  |
| turnover | 3 | 2 | his review notes of 24 Oct: a clip needs 1-2 s after the event to see who ends with the ball |
| transition | from secure catch | to first shot |  |
| default | 3 | 3 |  |

- the reviewer can extend any window
- replay and review-centre footage is never labelled (his rule 5); a clip that shows only a replay is returned as misaligned
- the label follows the final ruling after a review (his rule 6)

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `median_item_time_target_s` | 20 | s | R-HR-02 asks a median of 20 s per review item | measured: met for turnovers (median 13.6 s between saves, 195 items); not met for screen tags (81 s per tag, first session) |

**Tools.** What a tool must do:

- Runs on the owner's Mac with the video on local disk. Licensed broadcast video is never uploaded to a hosted labelling service.
- Steps one frame at a time and stores the frame index, for every label that is a time (K07: the hand label itself is +-1 frame).
- Stores the label_row_fields with every label, and the time he spent on the item.
- Shows a pre-label only where the policy allows it, and can show an item blind.
- Exports plain files (JSON or CSV) that the consistency checks read.

| Tool | What | Licence | Hosting | Note |
|---|---|---|---|---|
| review tool | the local review tool he already uses: item review (turnovers) and the screens tagging page | own code | local | no box, track or point drawing; frame stepping must be added for time labels |
| cvat | CVAT, self-hosted: boxes and tracks with key frames and interpolation, points, attributes per box | MIT (to be confirmed in the licence register, R-HR-14) | local (Docker) | the standard tool for the key-frame track protocol the published sets use |
| label studio | Label Studio community edition: timeline segments, audio regions, classification | Apache-2.0 (to be confirmed in the licence register) | local | no interpolated tracks worth the name; overlaps the review tool |
| fiftyone | FiftyOne: browsing, filtering and checking a labelled sample; not a labelling tool by itself | Apache-2.0 (to be confirmed in the licence register) | local | useful for the session's checks, not needed by the owner |
| roboflow | Roboflow: hosted labelling | commercial service | their cloud | excluded: the video would leave the machine |

Fit per label unit:

| Unit | review tool | cvat | label studio | fiftyone | Choice | Why |
|---|---|---|---|---|---|---|
| item | yes | no | partly | no | review tool | his measured 27.5 s per turnover item was made in it |
| possession | yes | no | partly | no | review tool | the atomic screen tags are its schema |
| event | partly | partly | yes | no | review tool | one tool for everything he reviews by clip; frame stepping is the only missing part |
| instant | partly | no | partly | no | review tool | a clock instant is a zoomed crop strip with one confirm key: a page of the review tool |
| interval | partly | partly | yes | no | review tool | state intervals are confirmed as change points on a clip; Label Studio would be the fallback if the page is not built |
| chance | yes | no | partly | no | review tool | as possession |
| clip | yes | partly | partly | no | review tool | as item |
| frame | partly | yes | yes | partly | review tool | a frame class is one key press on a still |
| box | no | yes | partly | no | cvat | boxes need drawing and correcting |
| player-frame | no | yes | no | no | cvat | identity truth is a hand-verified track: key frames, interpolation, an id per track |
| track | no | yes | no | no | cvat | as player-frame |
| point | no | yes | partly | no | cvat | floor points are clicked landmarks with a name each |

**Recommendation.** Two tools. The local review tool stays for everything he reviews by clip with keys alone (items, possessions, instants, intervals, frame classes). CVAT, self-hosted, is needed from the first step of the order: boxes, tracks, points, and for now every set with pixel clicks or stepped frame marks on players (by_set). Frame stepping and a point click are asked of the review tool (FU-30, FU-34); a set moves back to it when they exist. FiftyOne is optional for the session's own checks. Label Studio and Roboflow are not used. Both licences are entered in the licence register before the first label (R-HR-14).

**The guide.** One versioned chapter of docs/data/gold_v1_guide.md per label type, with definitions, edge cases and examples, before a label of that type counts (R-HR-15). Every label row cites the guide version. His turnover review notes of 24 Oct (12 rules: control first, offense and defense per sequence, deflector and recoverer, replays never labelled, final ruling, merged duplicates, 1-2 s after the event, the official steal rule) are the turnover chapter. No notes exist for any other label type. The draft is `docs/data/gold_v1_guide.md`.

## 11. Freeze and versions

States of a set: draft, labelled, checked, frozen.

- Gold-v1.0 is frozen when every set of the minimum schedule is labelled and checked: the manifest lists every item and its hash is recorded (R-VA-01). Sets of the full plan join as gold-v1.N minor versions, each with its own manifest hash.
- A frozen label is never edited. A fix makes gold-v1.1: changelog rows (item, old value, new value, why, who, when), a new manifest hash, and both versions kept.
- Every gate report names the gold version. After a fix, the gate is re-run on both versions and the changed items are listed.
- Error audit after a model run (versioning.error_audit): items on which the model disagrees with gold at high confidence are label-error candidates; published experience is that about half of them are. Auditing only those would move gold toward the system it scores, because items on which gold and the model are wrong together never come back. So every model-picked item is paired with one gold item of the same set drawn at random, both groups are shown blind and mixed, with no value of the system, and the gate is reported on the version before the audit and on the version after it. The hold game is never audited this way.

- **Never trained on.** Training, tuning and bake-off manifests contain no gold item id, no frame of a gold clip and no clip of a held-out game (R-HR-07). Both tests (item ids; games by sampler.py --leak-check) are run before every fit and every bake-off and logged in the run record.
- **The unseen game.** G04 is labelled last, by the same guide, by the owner alone. "Unseen" means unseen by the system and by whoever tunes it; the tuning streams are sessions, so no session labels or reviews G04 (split_rules.hold_game). Each gate reads it once per release candidate; a second read needs a new release candidate. Its labels are a schedule of their own after the freeze of gold-v1.0 (budget.schedules.hold_game).
- **Regression.** Each model version re-runs every gold test of its phase and of earlier phases (R-VA-09). The tolerance of that check (a drop of more than 1 point blocks) is read on the same labels as a paired test.

**Gold v0 into gold v1.** The interim turnover set of 24 Oct 2026: 202 items from 11 games, registered and frozen as it is (R-VA-17).

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `items` | 202 | items | size of gold v0 | measured: private gold v0 file |
| `owner_decided` | 146 | items | decided by his first pass, his second pass or a proposal he accepted | measured: private gold v0 file, field decided_by |
| `session_resolved` | 56 | items | decided by the session's resolution (22 at confidence 85-92, 34 at 75-84) and not shown to him again | measured: private gold v0 file, field decided_by |
| `expected_wrong_among_resolved` | 12 | items | about 12 of the 56 are wrong by the pilot rates | calc: 22 x 1/22 + 34 x 3/9 = 12.3 from the pilot of 11 Nov (small samples) |
| `exhibition_items` | 25 | items | items of the exhibition game, 16 of them session-resolved, 9 "not a turnover" | measured: private gold v0 file |

1. The 56 session-resolved items are labelled by him blind: the item is shown without the session's resolution, because 34 of the 56 were resolved at confidence 75 to 84, the band in which the pilot was right on 6 of 9, and a shown answer would pull him toward the errors the policy exists to catch. After he has keyed an item, a difference from the session's resolution is shown once as "look again" (OD-GL-1). About 40 minutes at his hard-item speed of 42.7 s.
2. The exhibition items are redone in full: they have no play-by-play, most were session-resolved, and his notes ask a full second pass for caption-only items.
3. Gold v0 is a sample of flagged items, not of turnovers. It can serve the attribution rows (who is charged, steal credit, the "not a turnover" rule). Recall of turnovers needs every turnover of the core games: GS-TAC-01 adds that census.
4. Gold v0 keeps its name and hash. The confirmed items enter gold-v1 as part of GS-TAC-01 with their v0 item ids.

## 12. Truth better than hand labels

replaces = the test reads the source instead of a hand label. checks = the source is compared with the hand labels and every difference is listed. never = the source may not be used as truth.

| Source | Role | For | Limit | Evidence |
|---|---|---|---|---|
| official box score | replaces | final score, points per player, fouls charged, turnovers and steals as credited, minutes | it is the record of what was credited, not of what happened: R-DQ-17 measures the gap per venue | definition: an official record is the truth of the quantity it records |
| play by play | replaces | which scoring event, foul, substitution and timeout happened and in which order; the ten gate rows of traceability.no_hand_label_rows | checks only for times (clock to the second, and late) and for locations | measured: results/live_state_test/measured_sensors.json - the play-by-play wall clock steps backward on 13 % of rows |
| play by play shot location | checks | the first external check of L1 to L5 together (milestone M1): the tracked shooter at the shot time must land on the play-by-play coordinate of the shot | it is a truth only after its own check on film: the side and the court end of each provider (12 corner threes) and the region on 86 shots (GS-TAC-12, order 4, before M1). A wrong sign flips every shot. Checked so far: one provider on 4 makes | measured: results/gold_test/sampler.json measured_counts - play-by-play shot rows with a coordinate on the five tactics games |
| play by play lineups | checks | identity and substitution labels (CC-03) | a substitution is logged at the dead ball, seconds before or after the player steps on (GS-STA-08 measures the lag) | requirement: identity_pack:substitution_timing |
| scorebug ocr | checks | clock and score labels, as the pre-label of GS-STA-01 | a machine reading with a 1.7 % reject share; it is what G5 tests, so it cannot be its own truth | measured: results/live_state_test/measured_sensors.json |
| ncaa statisticians manual | replaces | the rule for turnover, steal and rebound attribution | a rule source: it decides how a seen event is credited, not what was seen | measured: private rule notes of the turnover review (24 Oct 2026) |
| shottracker ids | never | identity | not available: MSU staff did not respond (OD-GL-4). If it is ever shared it first checks hand labels on at least 300 player-frames, and replaces them for home games only if it agrees on all of them | decision: owner, 11 Nov 2026 |
| session labels | checks | completeness ("look again" lists) and agreement figures | never gold by themselves (OD-GL-1) | decision: owner, 11 Nov 2026 |
| model output | never | anything | the system under test is never its own truth. Truth is never interpolated along a chain of the system, only along a hand-verified track | requirement: identity_pack:gold_sample |

**Vision sets: what nobody labels.**

- **play by play shot rows.** The list of shots, with make or miss, is the sampling frame of the shot part of GS-VIS-08. Nobody labels which shots exist.
- **play by play lineups.** The ten players on the court give the pick list of GS-VIS-05 and the check CC-03. They are never the label.
- **hand verified tracks.** A track of GS-VIS-04 carries its player, and so his number and team. Where GS-VIS-04 exists, R-ID-04 and the jersey pairings of G05-G07 are read on it without a new label.
- **shottracker ids.** Not used: MSU staff did not respond (OD-GL-4). No vision set waits for them.

**State sets: what nobody labels.**

- **final score and score events.** The box score and the play-by-play are the record of every score change, its points (2 or 3) and its order. No make is labelled as "a make happened": the list of makes is the play-by-play (GS-STA-03 marks only the frame).
- **free throw sequences.** How many free throws, made or missed, by whom: play-by-play. Hand labels add only what it does not hold: lane occupants and the routine times (GS-STA-07).
- **fouls type and players.** Which foul, on whom, in which order: play-by-play (R-RF-02 and R-RF-03 are rows without hand labels). The whistle onset is GS-STA-05; the contact mechanism is GS-STA-06, because this feed writes "Foul on <player>" and no type.
- **timeouts and reviews.** Which timeout or review and whose: play-by-play. Their video time is the whistle or horn of GS-STA-05.
- **possession count and start type.** Possession count (R-MD-04) and start type (after a make, a rebound, a turnover) follow from the play-by-play order. He keys the tempo class only.
- **substitution names.** Who came in for whom is the play-by-play claim that GS-STA-08 checks on video; it is never the label.
- **live state grades and returns.** The live-state rows on grade honesty, impossible values, return behaviour, the cost of refusing readings and the full read stream (ACC-LS-H1 to H5) are scored on real scorebug readings that were hidden on purpose. They need no hand label. Only ACC-LS-G1 (GS-STA-01) and ACC-LS-G2 (GS-STA-03) read gold.
- **possessions and restart vocabulary.** R-SR-05 (possessions and chances) and R-SR-08 (restarts) are not label-needing rows of the inventory. Their truth rides on the control-state intervals of GS-STA-04 and the throw-in items of GS-STA-07.

## 13. Budget and shared passes

Hours of a set = sum over its work items of items x seconds per item / 3600 (active time). Re-show of a set = max(reshow_share x its items, 60 items, or all of them if it has fewer) at its mean seconds per item. Clock hours of a schedule = active hours x (1 + overhead_share) + re-show hours. Weeks = clock hours / weekly budget. tools/specgen/gold/gllib.py --budget computes all of it from the records; the lint holds the figures below to that.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `weekly_budget_h` | 2 | h | default weekly review budget, and about the rate he has labelled at since 24 Oct. The answer to OQ-GL-10 (at least 5 h a week) is his to commit to: until he names the rate (to-do TD-02) every schedule is printed at 2, 5 and 10 h and the weeks at 2 h are the ones to plan with | requirement: R-HR-04 |
| `weekly_budget_mid_h` | 5 | h | a middle rate the schedules are also given for; he chooses | assumed: two or three sessions a week |
| `weekly_budget_high_h` | 10 | h | the highest rate the schedules are given for | assumed: about 1.5 h on every day of the week; above this the 7-day gap of the blind re-show starts to bind |
| `overhead_share` | 0.15 | share | clock time over active time inside a session (pauses, tool friction) | measured: his turnover first pass - 101.8 min on the clock for 195 items at 27.5 s active (89.4 min): 14 % |
| `reshow_share` | 0.05 | share | blind re-show, raised per set where min_items asks for more | requirement: R-HR-06 |
| `owner_s_turnover_item` | 27.5 | s | his active time per turnover item, first pass | measured: label timestamps of 24 Oct 2026, 195 items (gaps over 300 s dropped) |
| `owner_s_turnover_hard_item` | 42.7 | s | his active time per disputed turnover item, second pass | measured: label timestamps, 45 items |
| `owner_s_screen_tag` | 106 | s | his active time per screen tag. This is the rate the budget uses | measured: tag timestamps, 50 tags on 24 possessions, first session on a new tool: an upper value |
| `owner_min_screen_possession` | 3.3 | min | his active time per possession looked at for screens. A check of the rate above, not a second rate: 3.3 min over 2.1 tags is 94 s per tag, 11 % below the 106 s. The two were read off the same session in two ways; the budget keeps the higher | measured: the same session |
| `screens_per_possession` | 2.1 | tags | tags per possession looked at | measured: 50 tags on 24 possessions of one game; weak |
| `published_box_s` | 7 | s | one box by four clicks; 35-42 s when drawn and verified | published: Papadopoulos et al. 2017 (research C.5) |
| `published_point_s` | 2.4 | s | one point click; 0.9 s for each further point of the image | published: Bearman et al. 2016 (research C.5) |
| `published_dense_tracks_h_per_30s` | 2 | h | full multi-object tracks by key frames, from scratch | published: Scott et al. 2024, TeamTrack (research C.5): 100 minutes of play would be about 400 h, so dense tracks are never the owner's work |

**Passes.** A pass is one visit to one kind of item: a still, a clip, a possession. Every work item of every set lies in exactly one pass. A work item that no shared pass names is a pass of its own set. The time of a visit is counted once, in the set that opens the item; a set that adds keys to an open item counts only its keys. The lint refuses a work item named in two passes.

| Pass | Name | Visits | What one visit gives | Fills | Hours |
|---|---|---|---|---|---|
| PASS-01 | gold-frame stills | 392 stills | the stills of the list that are opened in stage 1: floor points and the rim take the first 294, boxes the first 367, ball frames the first 392. Stage 2 of the box set opens the other 343. `list_size`: 735 stills (the seeded list the sampler writes: the first 367 are stage 1 of the box set, the rest is its stage 2 and the reserve of the order) | GS-VIS-09: landmark frames, ground points, grounded feet, rim marks; GS-VIS-07: ball stills; GS-VIS-01: boxes of the designated team, boxes of the designated team, stage 2, ground points of the other team, ground points of the other team, stage 2, count and phase keys, count and phase keys, stage 2, rejected draws, rejected draws, stage 2; GS-VIS-03: referee boxes; GS-VIS-02: slice keys on gold frames, slice keys on gold frames, stage 2, facing arrows with stance keys; GS-STA-06: role stills | 15.86 |
| PASS-02 | made-basket clips | 208 clips | one clip per made field goal of the four timing games: the make frame, the score-change frame of the bug and, on home games, the assist audit | GS-STA-03: field-goal makes; GS-STA-02: score-change frames; GS-TAC-05: assist audit | 1.60 |
| PASS-03 | call items | 125 calls | one look at a foul or violation gives contact frame, signal frame and calling official (whistle set), then mechanism and signal code (officials set) | GS-STA-05: call latency; GS-STA-06: call items from the whistle set, new call items, contact-seen key, primary-area flag | 1.33 |
| PASS-04 | touch items | 294 touches | one touch per sampled possession of the core games: catch and release frames first, then footwork, the defenders' reactions, the rated decision and the second marks | GS-VIS-08: touch items, next catches; GS-TAC-05: footwork touches; GS-TAC-07: pass reactions; GS-TAC-13: rated decisions, catch and first-action marks, onset marks | 7.58 |
| PASS-05 | shot items of the five tactics games | 270 shots | one clip per sampled shot: shot family and hand, contest keys, rim defender, landing and spot | GS-TAC-04: shot items; GS-TAC-05: contest keys; GS-TAC-07: rim defender, landing flag, landing points | 1.81 |
| PASS-06 | chain-pass chances | 60 chances | the first 60 chances of the shared possession order: every pass is tagged, and the chance-start record is read from the same viewing | GS-TAC-04: chain-pass chances watched, pass tags; GS-TAC-11: chances shared with the chain pass; GS-TAC-05: deflection marks | 1.91 |
| PASS-07 | drives | 86 drives | the drives found in the drive scan carry the lift, drift, shake and fill timing of the named-spot checks | GS-TAC-04: drive-scan chances watched, drive tags; GS-TAC-12: drives watched for responses | 1.78 |
| PASS-08 | tagged screens | 500 screens | a screen he has tagged is opened again only for keys: switch timing and the matchup tag ride on it. 450 are new tags, 50 exist | GS-TAC-02: tagging pass, attribute pass; GS-TAC-07: switch timing, screen tags | 15.49 |
| PASS-10 | hand-verified identity tracks | 30 blocks of 5 live minutes | the dense blocks of the identity set, five per game on six games. The 25 track clips lie inside the blocks of the core games and carry their own tracks, which the dense set reuses | GS-VIS-04: stretch starts, encounter checks, orientation slices; GS-VIS-10: track starts, track encounter checks, box audit | 8.57 |

The 9 shared passes hold 55.93 h; 29 passes of single sets hold 70.59 h. Work items in two passes: 0.

**Overlap credit OC-1** (GS-VIS-04, GS-VIS-02), `hours`: 0.78 h. the slice sample of the identity set asks 931 slice confirms on the core games; the pose set has already keyed the slice of about 1,100 player-frames inside the dense blocks of those games. Applies when both sets are labelled. The sampler then takes the keyed player-frames of GS-VIS-02 that lie inside the dense blocks first for the slice sample of GS-VIS-04.

**Overlap credit OC-2** (GS-VIS-10, GS-VIS-04), `hours`: 0.53 h. the 25 track clips lie inside the dense blocks of the core games; their 250 stretch-start picks and 150 encounter checks are made once, in the track set, and the dense set reuses them. Applies when both sets are labelled. The track clips are labelled first (order 3); the dense set (order 10) takes their tracks as they are.

**Schedules.** filled on 4 Dec 2026 from the records of pack 0.1.1 (gllib.py --budget; results/gold_test/budget.json). Active hours are the owner's time with the pre-labelling the records allow and no more. Session time is not in these figures. Work marked stage 2 waits for a trigger and is in neither schedule (stage_2); the dropped set GS-VIS-06 is in neither; the hold game has a line of its own (hold_game). Before review loop 1 (pack 0.1.0): minimum 15 sets, 56.65 h active, 69.5 h on the clock; full 33 sets, 124.44 h active, 155.8 h on the clock. Pack 0.1.2 (11 Dec 2026) changes no figure: no label set draws from the two recordings added after the draw.

- **minimum.** the 16 sets that open G1-G8 on the three core games (with the extra games the identity rows ask and the twelve clock games) and give the build its first truth: the first step of the named-spot checks (M1) joined in 0.1.1. The shot-type set (the L0 truth, 5.73 h) is outside it, as the owner accepted on 3 Dec (OQ-GL-12). With that set inside, which is OQ-GL-23, the schedule would be 17 sets, 59.97 h active and 73.5 h on the clock: 37 weeks at 2 h a week. Rule: every set_index entry with in_minimum true. hours counts every scheduled part of those sets (no stage-2 work; no work item marked in_minimum false); gate_parts_hours counts only the parts a gate reads (hours_split, hours_gate_parts or hours_first_step of the record).
- **full.** every set of the index that is not dropped. Rule: the 32 sets left after the owner dropped GS-VIS-06, without stage-2 work. gate_parts_hours is the figure of the minimum schedule: no set outside it is read by a gate.
- **stage 2.** work that waits for a trigger and is in neither schedule: the second half of the gold frames (boxes, ground points, count keys, rejected draws of GS-VIS-01; slice keys of GS-VIS-02). The trigger and the open question are in each record (stage2). 5.13 h.
- **hold game.** the labels of the unseen game G04, which the owner accepted on 3 Dec 2026 (OQ-V6, OQ-S7). A line of its own, after the freeze of gold-v1.0: the gate parts only, at the per-game share of each set, without the dense identity tracks. The owner labels them alone; no session labels or reviews a frame of G04 (versioning.hold_game). They cannot start before the pipeline has run on G04 (TD-14). Rule: per set: the scheduled gate-part hours of the record, less less_h, divided by games (the gold games those parts sit on). gllib.hold_game_schedule recomputes it. 9.95 h.

The hold game, per set: GS-VIS-01 1.67 h; GS-VIS-02 1.25 h; GS-VIS-03 0.30 h; GS-VIS-05 0.54 h; GS-VIS-07 0.44 h; GS-VIS-08 1.39 h; GS-VIS-09 0.90 h; GS-VIS-10 0.48 h; GS-STA-01 0.62 h; GS-STA-02 0.47 h; GS-STA-03 0.24 h; GS-STA-04 0.89 h; GS-STA-05 0.47 h; GS-STA-08 0.29 h.

## 14. The cut list

Dropped in this order when the hours run out. saves_h is the active time of the named work items (the whole set where scope says so). loses are the rows whose every test reads only the cut parts; a whole-set cut loses every row the set serves. The lint recomputes both. After CUT-12 whole tactics sets are dropped from the end of the order (32, 31, 30 ...); the screens go last among them, because K04 reads them. A cut marked applied is no longer a choice: the owner has taken it. A set of the minimum schedule is never dropped whole: its n is reduced (reductions), and each reduction is an open question, because it loosens a bound.

The 12 cuts save 14.82 h and cost 30 rows, none of them a gate row.

| Cut | Set | What is dropped | Saves (h) | Rows lost | Why |
|---|---|---|---|---|---|
| CUT-01 | GS-TAC-14 Coach reactions, conduct gestures, bench counts | the whole set | 0.98 | R-CC-04, R-CC-10, R-CC-11 | P5 rows only; no other set rides on its items |
| CUT-02 | GS-VIS-06 Appearance card items | the whole set | 0.21 | R-ID-16 | applied: the owner accepted OQ-V4 on 3 Dec 2026. The row asks protective equipment, which he ruled out on 11 Nov. The set is dropped from both schedules (set_index dropped); its record stays until the keeper removes the row (FU-17) |
| CUT-03 | GS-STA-05 Whistles, call latency and audio events | commentary words | 0.97 | R-AU-01 | a Should row; no model uses commentary yet (OQ-S6 of sets_state) |
| CUT-04 | GS-TAC-13 Rated decisions and doubled timing marks | the whole set | 2.38 | R-CO-01, R-CO-02, R-CO-03, R-VL-05 | second blind marks for timing rows of 80 to 100 ms (P5); the first marks stay in GS-VIS-08 and GS-TAC-07. The timed runs between court lines left this set in 0.1.1: they are the speed truth of M0 and sit in GS-VIS-10, which no cut touches |
| CUT-05 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | after timeout possessions | 1.23 | R-EV-15b | the row is still to calibrate and waits for the set vocabulary of GS-TAC-10 |
| CUT-06 | GS-VIS-09 Floor points and court mapping error | coach points, coach box clips, secondary cameras | 0.87 | R-CC-09, R-VI-22 | two Should rows of later phases; G8 reads none of these parts |
| CUT-07 | GS-STA-06 Officials, signals and calls | the whole set | 3.64 | R-DT-12, R-RF-04, R-RF-05, R-RF-08, R-RF-11, R-RF-12, R-RF-14, R-RF-16, R-RF-17 | needs the officials' manual chapter in the guide first (OQ-S5 of sets_state); no gate reads it |
| CUT-08 | GS-STA-05 Whistles, call latency and audio events | horns, music flags, crowd seconds | 0.70 | R-AU-04, R-AU-05, R-AU-06 | Should rows of P2 inside a minimum set; G7 reads whistles and calls only |
| CUT-09 | GS-STA-04 Ball-control state, possessions and frontcourt status | closely guarded holds | 0.48 | R-SR-19 | a Should row of P2 inside a minimum set; G6 does not read it |
| CUT-10 | GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | shot clock at shot, clock discontinuities | 0.39 | R-PS-11, R-VI-02 | G5 does not read these two parts |
| CUT-11 | GS-VIS-11 Camera shot type, replays and stat graphics | stat graphics | 0.47 | R-VI-21 | typed graphics text; the replay and shot-type parts stay |
| CUT-12 | GS-TAC-03 Cuts and movement primitives | class hit audit | 2.50 | R-ST-28, movement_grammar:cuts | stage 2 audits the hits of a cut detector. The freeze that forbade such a detector is lifted, so this is no longer an early cut: it is the last one, taken only if no cut detector has run on the five tactics games when the set opens |

**Reductions** (a set of the minimum schedule is never dropped whole; its n is reduced, and each reduction loosens a bound).

| Reduction | Set | What | Saves (h) | What it costs | Question |
|---|---|---|---|---|---|
| RED-01 | GS-STA-01 Game clock and scorebug | 808 visible clock instants instead of 2,416 | 3.57 (calc: (2,416 - 808) x 8 s / 3600) | the 99.5 % clock row is read with a still looser bound. What 808 instants are worth has not been drawn: by the design effect of the 2,416 (2.254) they would be about 360 effective instants, which bound the row near 98 %, not at the 98.5 % pack 0.1.0 stated | OQ-GL-11 |
| RED-02 | GS-VIS-01 Person boxes and non-player exclusion | boxes on the first 367 gold frames instead of 735 | 4.52 (calc: 9.52 - 5.0 h, the stage-2 work items of GS-VIS-01) | the row "at most 0.5 % lost" of G1 is shown with the bound at 98.7 % instead of 99 %; G2 is shown with the bound at 97.6 % instead of 98 % and each pairing at 93 % instead of 94 %; the common orientation slices of the pose set hold about 250 player-frames instead of 405 until stage 2 or more top-up boxes exist (OQ-V8) | OQ-V1 of sets_vision |
| RED-03 | GS-VIS-04 Identity player-frames | the dense identity set is put off | 4.29 (calc: 7.89 - (6.29 - 3.22) - 0.53) | G3 cannot open: the zero-swap row R-ID-01 and the crossing and re-entry rows have no exposure. The session work of the dense set (unmeasured, large) also falls away. The track scores of L3 are not touched: the track clips carry their own tracks since 0.1.1 | OQ-GL-1 |

## 15. Evidence: the plan drawn on the real pool

The sampler (`tools/specgen/gold/sampler.py --build`, seed `20261202`) drew the plan on the private pool: 38 recordings, 33 with a clock map, 33 with a possession cut. 64 parts are reported for the 33 sets: 49 are drawn or are a census (8 of them short), 4 strata wait for P1 detections and 10 ride on other sets. What the pool showed against what the records assumed is in `results/gold_test/README.md`, section 2.

**Parts that are short on the real pool.**

| Set | Part | Target | Filled | Short | Note |
|---|---|---|---|---|---|
| GS-STA-03 | free throw makes | 65 | 62 | 3 |  |
| GS-STA-05 | dead ball windows | 400 | 139 | 261 | stretches of the clock map in which the game clock stands; whistles, horns and the music flag are marked inside |
| GS-STA-06 | calls | 125 | 105 | 20 | call kind is the play-by-play proposal (this feed has no foul type); he keys the real kind |
| GS-STA-06 | block charge scan | 250 | 244 | 6 | fouls of the seven games of the set, in seeded order; block or charge is found by eye |
| GS-TAC-08 | possession census | 675 | 671 | 4 |  |
| GS-TAC-09 | changes other | 86 | 78 | 8 |  |
| GS-STA-07 | after timeout possessions | 98 | 82 | 16 | on the games with a possession cut; the source-tier replay adds its own once its cut exists |
| GS-TAC-01 | core census | 66 | 58 | 8 | play-by-play turnover rows; caption hits and the session's missing-event candidates are added when the census opens |

Reproducibility: the same pool and seed give the hash `b25eb1bc8aa59132`; the synthetic pool gives `16e32ce060efcf64` on any machine (`tests/gold/test_sampler.py`).

## 16. Acceptance of this pack

| Id | Level | Metric | Scope | Threshold | On fail |
|---|---|---|---|---|---|
| ACC-GL-1 | lint | lint | this pack | tools/specgen/gold/gllib.py --check reports 0 problems | spec defect - fix before 0.1.x is accepted |
| ACC-GL-2 | lint | traceability | the 289 entries of the research inventory | every label-needing row is served by a set, carried by a merged parent or listed out of scope with a reason; every set serves at least one such row; every served id exists | add the set, or cut the set nobody reads |
| ACC-GL-3 | lint | sample sizes | every n of every set | the power.py call stored as its basis gives the same labels and clusters within 1; every examined round number re-runs | the n is not a plan: recompute it |
| ACC-GL-4 | sampler | manifests | every set whose strata need no vision (results/gold_test/sampler.json); the strata that need detections are listed as after_detections with the way they are filled | every stratum is filled to its planned count or listed as short with the count found; the same pool file and seed give the same manifest hash twice; every drawn item has an inclusion probability above 0 and at most 1, and it is the probability the draw gives (tests/gold/test_sampler.py checks the two-stage and the forced-first draws against simulation) | sampler defect, or the stratum does not exist in the pool: say so in the set |
| ACC-GL-5 | lint | hygiene | every file of the pack in the repo | 0 game keys, 0 game dates, 0 clip paths, 0 label rows; games appear as codes G01.. only | remove it; the mapping stays private |
| ACC-GL-6 | labelling | agreement | every label type before its freeze | self-agreement >= 0.95 on max(5 %, 60) blind re-shows; the agreement statistic of the set at or above its threshold; owner against session reported | the label type is paused; the guide is fixed; the items are queued again |
| ACC-GL-7 | lint | every gate has its labels | G1-G8 | every row of a gate list that needs hand labels is served by a set of the minimum schedule | the gate cannot be opened: add the set to the minimum schedule |
| ACC-GL-8 | labelling | label honesty | every gold item | 100 % carry the label_row_fields and the owner's confirmation; 0 gold items whose only labeller is the session | the item is not gold |
| ACC-GL-9 | freeze | frozen and never trained on | every frozen version | manifest hash recorded; the intersection of gold item ids with every training, tuning and bake-off manifest is empty; at game level no development game holds a gold item and sampler.py --leak-check names no held-out game in any such manifest; the hold game has one logged read per release candidate and no session label | the run is void; the leak is removed and logged (versioning.holdout_log) |
| ACC-GL-10 | lint | hours | every set, every pass, both schedules and the cut list | hours of a set equal the sum of items x seconds / 3600 of its work items to 0.05 h; no work item lies in two passes; a schedule equals the sum of its sets less the overlap credits, and its weeks follow from the formula to 0.1; every cut saves the hours of its work items and loses exactly the rows its parts carry | budget defect |

## 17. Open questions for Aldemir

24 questions of the pack and 27 of the three set files. Aldemir answered the questions of 2 Dec with "yes to all recommended" on 3 Dec 2026. He answered OQ-GL-21 on 2026-12-11. 45 are answered, 16 of them with a to-do that a yes could not close, and 6 are open (asked by the review of 4 Dec). Decisions that bind the plan:

- OD-GL-1 (2026-11-11): Labels made by Claude count as gold only after the owner confirms them; every label records who made it.
- OD-GL-2 (2026-11-11): One labelling queue: failed gold first, then disagreement times impact, plus a 10 % random audit.
- OD-GL-3 (2026-11-11): The identity metric is zero wrong locked labels plus a coverage figure whose target is set after gold-v1.
- OD-GL-4 (2026-11-11): MSU staff did not respond: no gold sample may depend on staff data (ShotTracker ids, staff vocabulary).
- OD-GL-5 (2026-11-11): No face data and no headshots anywhere.
- OD-GL-6 (2026-12-03): The build freeze is lifted. Every pipeline layer is measured on real video; a parameter is accepted only when the lower end of its 95 % interval meets its target, with games as the sampling unit, on games never used to choose a model, a threshold or a feature (docs/build/MISSION.md).
- OD-GL-7 (2026-12-03): Yes to all recommended: the recommended answer of every open question of every pack is accepted. Questions that a yes cannot close (a number, a measurement, an action, a source) became dated to-dos (section to_dos).
- OD-GL-8 (2026-12-11): Yes to all recommended, on the list the lead put to him (the owner-answers record of 11 Dec 2026 in docs/decisions). Of this pack the list held one question, OQ-GL-21: of the two recordings at 59.94 fps one is held out and one is a training game, and the lead assigned which (G37 held out, G38 training). The other open questions of this pack were not on the list and stay open.

### To-dos

A question whose recommended answer needs more than a yes is answered_to_do: the yes is recorded, the records are changed as far as the yes allows, and the rest is one row here with who holds the next step and what it waits for. The lint holds every answered_to_do question to a row.

| Id | Who | Question | What | Waits for | When |
|---|---|---|---|---|---|
| TD-01 | Aldemir | OQ-GL-1 | Decide whether the dense identity set (GS-VIS-04, 7.9 h) is labelled on the 720p recordings. | the legible-read rate of the first 386 jersey windows and the substitution lag of the first two games (about 3.8 h of labels) | when orders 6 and 7 are done |
| TD-02 | Aldemir | OQ-GL-10 | Name the weekly labelling rate. | a number from him: 2, 5 or 10 h a week. At 2 h the minimum schedule takes 33 weeks, at 5 h 13 (37 and 15 with the shot-type set inside, OQ-GL-23) | before the first label |
| TD-03 | Aldemir | OQ-GL-11 | Time the first 100 clock instants; then 2,416 instants or 808, and one instant per run or every k-th second. | his seconds per instant (4 s or less keeps the 2,416) and the measured correlation inside a run | first sitting of order 13 |
| TD-04 | session | OQ-GL-9 | Measure the correlation inside a cluster on the first 10 % of each set and re-size the rest. | the first labelled batch of each set | per set |
| TD-05 | session | OQ-V1 | Run the person filter on the 367 frames of stage 1 and say whether stage 2 is triggered. | stage 1 labelled and a person filter that was not tuned on these frames | after order 2 |
| TD-06 | session | OQ-V2 | Pilot box proposals of a public detector on 30 frames against his own boxes before any box is pre-filled. | his first 30 boxed frames; a detector that is not the pipeline's and shares no weights with it | first sitting of order 2 |
| TD-07 | Aldemir | OQ-GL-18 | Read the guide draft: general rules, anchor table and the first five chapters of the 0.1.1 order (floor points, person boxes, track clips, named-spot shot check, turnovers), with the points the review added. | about 40 minutes of his reading; no label counts before its chapter is signed | before the first label |
| TD-08 | Aldemir | OQ-GL-6 | Add the coverage value to the 23 tags whose coverage field holds a route; the session changes the tool to the three fields first. | the tool change (session) and about 10 minutes of his time | before order 19 |
| TD-09 | Aldemir | OQ-T2 | Label the 40 session-resolved turnover items blind and redo the 25 exhibition items. | about 55 minutes of his time | order 5 |
| TD-10 | Aldemir | OQ-T12 | Correct the video rule for an assist in the guide. | his correction of one paragraph | before the first basket of GS-TAC-04 is keyed |
| TD-11 | Aldemir | OQ-GL-19 | Install CVAT on the Mac and enter both tool licences in the licence register. | an action from him (follow-up FU-30) | before the first label: order 1 needs it |
| TD-12 | session | OQ-GL-19 | Add frame stepping, the blind mode, the time per item and a frame mark to the review tool. | the tool work (follow-ups FU-30 and FU-34) | before order 4, the first set on the review tool |
| TD-13 | session | OQ-S5 | Get the officials' manual chapter on positions and rotations into the guide. | a source: the chapter is not in docs/rules. If no public copy exists the owner is asked | before GS-STA-06, order 22 |
| TD-14 | session | OQ-GL-14 | Run the per-game pipeline (clock reading and play-by-play cut, no detector) on G04 and G17. It is a script run: no session looks at a frame of G04. | the run (follow-up FU-31) | before the first timing label; the hold-game schedule waits for it |
| TD-15 | session | OQ-GL-21 | Size the 59.94 sets on G37: say which frame-critical parts of the game that is G05 are labelled on the 59.94 fps recording in place of the 30 fps one (the dense identity blocks of GS-VIS-04, the substitution windows of GS-STA-08, the jersey top-up windows of GS-VIS-05, stepped time marks of the tactics sets), with the hours of both schedules before and after. | the per-game pipeline run on G37 (clock reading and play-by-play cut: a script run, no detector), a time map between the two recordings of the game (the 30 fps one is a replay with its breaks shortened), and the owner's answer to OQ-GL-22, because G37 shows the game of the M0 clip (holdout_log HL-03) | pack 0.1.3, before a frame-critical part is labelled on G05 (the substitution windows of order 7 come first) |

### Start here

The owner answered every question of 2 Dec with "yes to all recommended" on 3 Dec 2026. On 11 Dec 2026 he answered one of the seven questions the review of 4 Dec opened (OQ-GL-21: of the two 59.94 fps recordings G37 is held out and G38 is a training game). These are what is left: the other six, and the to-dos a yes could not close (section to_dos). The first four change what a pass means or which games count.

| Question | In short | Recommended |
|---|---|---|
| OQ-GL-20 | The build rule (games as the unit, the bound at the target) cannot be shown by gold-v1 for any layer. Accept two readings, within gold and the build rule where label-free truth exists? | Yes. Print "not shown" elsewhere, with the games it needs. Decide after M1 which sets get more games. |
| OQ-GL-22 | The M0 bake-off clip lies on the gold game G05. Redo the M0 choices on a development holdout game? | Yes. G05 stays in gold for the tactics sets; L1 to L3 are printed without it until then. |
| OQ-GL-24 | Clock row: a pass can say 98.75 %, not 99 %, on twelve games. Accept inside gold? | Yes. The 99 % tier is carried by the label-free check against the play-by-play on 33 games. |
| OQ-GL-23 | Shot-type set: you put it at order 17, outside the minimum (16 sets, 54.24 h, 33 weeks). Move it to third place and inside (17 sets, 59.97 h, 37 weeks)? | Yes: it is the L0 truth of the build. It stays at 17 until you say so. |
| OQ-V7 | Replay recall: you accepted "none missed of 299". Read 98 % and 99 % as shares on the same 300 replays instead (a pass then shows "above 95 %" and "above 96.5 %")? | Yes. A system at the target fails the zero rule 19 times in 20. The zero rule stays until you say so. |
| OQ-V8 | Your yes to 367 box frames also loosens G2 (97.6 % and 93 %) and the pose slices. Accept for the first pass? | Yes. Label stage 2 (5.1 h) only if the first model run lands inside those gaps. |

### Questions of the pack

**OQ-GL-1.** No recording in the pool meets the identity pack's recording standard (1080p, 59.94 fps): 34 are 720p at 30 fps, 2 are 1080p at 29.97 fps. By ACC-R1 none of them may feed player-level numbers. Should the identity gold set be labelled on these recordings anyway?

- Recommended: Label the two cheap measurement sets first (jersey numbers GS-VIS-05, substitutions GS-STA-08) on one 720p game and one 1080p replay. They give the legible-read rate at both resolutions. Decide on the dense identity set (GS-VIS-04) after that; do not spend its hours before.
- Status: answered yes on 2026-12-03, with to-do TD-01. Applied: Order: jersey numbers (6) and substitutions (7) come before the dense identity set (10), whose hours are spent only after their read rate and lag are known.

**OQ-GL-2.** Gate rows give a target but no pass rule. This pack reads "pass" as: the one-sided 95 % lower bound is at or above the target minus a tolerance (min(1 - target, 0.05) for gates, 0.10 for class rows). Without a tolerance a system exactly at its target passes in 5 % of runs. Agree?

- Recommended: Yes. The tolerance is the price of a finite test set; it is printed beside every gate result.
- Status: answered yes on 2026-12-03. Applied: statistics.decision_rules.share_gate and the two tolerance params. This is the within-gold rule. The build rule of 4 Dec 2026 is stricter (statistics.build_rule) and is OQ-GL-20.

**OQ-GL-3.** Game counts are defined three ways: 3 + 1 (gold-v1), at least 5 (identity pack, K04, R-ST-10, R-DF-01, five grammar files), and "game 1 / game 2" (three timing rows). This pack keeps 3 core games and 1 hold game, adds 3 extra games for the sets that need 5 or 6, and 9 light games for the clock only. Agree?

- Recommended: Yes. Extra games get only the labels of the sets that need them.
- Status: answered yes on 2026-12-03. Applied: game_pool.roles: 3 core, 1 hold, 3 extra, 9 light, 1 source tier. Since 0.1.1 the other 19 recordings are the 7 interim games that hold gold v0 and the 12 games of the development pool. Since 0.1.2 two recordings were added after the draw: G37 (held out, frame_rate_tier) and G38 (a training game).

**OQ-GL-4.** R-MB-04, R-VA-10 and R-SY-02 ask timing labels on "game 1" and "game 2" (the two tournament replays). One of the two must be the unseen hold game (it is the only other source, R-GT-01), and a hold game cannot also carry development timing labels.

- Recommended: One replay is the hold game. The timing labels move to the three core games plus the other replay.
- Status: answered yes on 2026-12-03. Applied: One replay is the hold game G04; the timing labels sit on the three core games and the source-tier replay G17.

**OQ-GL-5.** K04 asks at least 75 % on 300 screens from 5 games before fine coverages are shown. As a point rule a classifier at exactly 75 % passes in 53 % of runs. Read it as: lower bound at or above 0.65 on the 300?

- Recommended: Yes; and fine classes are reported one by one with their intervals, never gated one by one (23 screens per class on average).
- Status: answered yes on 2026-12-03. Applied: K04 is read as a lower bound of 0.65 on the 300 screens; fine classes are reported, never gated (follow-up FU-09).

**OQ-GL-6.** The coverage field of the screens tool has 8 values. Two of them (under, over) describe the on-ball defender's route, not the coverage; they are 23 of the 44 coverage values tagged so far. K04 has 4 coarse classes. May the tool split the field into coverage (drop, hedge, switch, blitz, ice, none) and route (over, under)?

- Recommended: Yes, with the map of enums.maps.coverage_tool_to_coarse. The 23 tags then need the coverage value added (about 10 minutes).
- Status: answered yes on 2026-12-03, with to-do TD-08. Applied: The field is split: coverage (drop, hedge, switch, blitz, none), route of the on-ball defender (over, under) and, new in 0.1.1, his position before the screen (ice), which the grammar keeps apart; ice no longer maps to contain_drop (enums.maps.coverage_tool_to_coarse).

**OQ-GL-7.** There is no second human labeller. R-HR-10 (kappa at or above 0.75), R-HR-14 (kappa on shared possessions) and the defense grammar ("two coaches, kappa at or above 0.6") assume one.

- Recommended: Measure two things and name them honestly: your agreement with yourself on blind re-shows, and your agreement with the session's blind labels. Use 0.80 for labels a gate reads and 0.75 elsewhere.
- Status: answered yes on 2026-12-03. Applied: quality_control: self-agreement on blind re-shows and agreement with the session's blind labels; 0.80 for labels a gate reads, 0.75 elsewhere. On the hold game there is no session label.

**OQ-GL-8.** So far the screen tags cover MSU's offense only. Coverages (K04) describe a defense; MSU's own defense is seen on the opponent's possessions.

- Recommended: Half of the sampled possessions are opponent possessions.
- Status: answered yes on 2026-12-03. Applied: GS-TAC-02 samples half of its possessions from the opponent's offense.

**OQ-GL-9.** Every intra-cluster correlation of this pack except the game-level one is assumed. May the first labelled batch of each set (the first 10 %) be used to measure it and to re-size the rest of the set?

- Recommended: Yes. It changes how many labels are asked for, never which items count.
- Status: answered yes on 2026-12-03, with to-do TD-04. Applied: Every record keeps its assumed correlation until the first 10 % of the set is labelled; then the set is re-sized.

**OQ-GL-10.** The weekly budget is 2 h by default (R-HR-04). At 2 h a week the minimum schedule (G1-G8 on three games) takes 35 weeks and the full plan 78 weeks; at 5 h, 14 and 31 weeks; at 10 h, 7 and 16 weeks. Which rate?

- Recommended: At least 5 h a week until the minimum schedule is done: at 2 h the first gate result is eight months away and P1 cannot start before it. The order of the sets does not depend on the rate.
- Status: answered yes on 2026-12-03, with to-do TD-02. Applied: Recorded as his intent. The schedules are still printed at 2, 5 and 10 h a week and planned at 2 h, the rate measured since 24 Oct, until he names the rate.

**OQ-GL-11.** The clock row asks 99.5 % of frames within 0.1 s. Shown with the bound at 99 %, that needs 2,416 confirmed clock instants (about 5.4 h at an assumed 8 s each). With the bound at 98.5 % it needs 808 (1.8 h). Which?

- Recommended: Time the first 100 instants. At 4 s or less keep the 2,416 (2.7 h). At more, take the 808: the clock is also checked against the play-by-play at every scoring event without any label (R-SY-01). The draw on the real pool supports both: twelve games give 2,416 instants at one per clock run, stop, window or bug return, with 2,042 effective instants after weighting. Only the last-minute stratum is short (156 of 360: twelve games hold 89 clock runs under one minute); its number is reported with its own interval and cannot be a gate of its own.
- Status: answered yes on 2026-12-03, with to-do TD-03. Applied: GS-STA-01 keeps 2,416 instants until the first 100 are timed. Since 0.1.1 the row is read at 98.75 %, not 99 %: the draw is worth 1,072 effective instants (OQ-GL-24).

**OQ-GL-12.** The shot-type set (GS-VIS-11, 5.7 h) was order 2 and in the minimum schedule because main-camera play was to be the frame of every still draw. The stills are now rejected with one key when they show a replay or a close-up, so no gate waits for it. It was moved to order 17 and out of the minimum schedule. Agree?

- Recommended: Yes. Do its replay part (2.1 h) whenever the live-state pack needs the replay recall; the rest after the gate sets.
- Status: answered yes on 2026-12-03. Applied: Accepted on 3 Dec as asked, and the records hold it: GS-VIS-11 is order 17 and outside the minimum schedule. The build that started the same day reads the live-play part as the L0 truth, so the review of 4 Dec would label the set third and inside the minimum schedule. That would depart from this answer. It is put to him as OQ-GL-23 and is not applied.

**OQ-GL-13.** The blind re-show is max(5 %, 60 items) per label type. Counted per set it costs 12.7 h in the full plan (4.4 h in the minimum schedule), and for small sets most items are shown twice. Count the floor of 60 per guide chapter instead, so that sets that share a chapter share it?

- Recommended: Yes. The chapters are fixed when the guide is written; until then the budget keeps the per-set figure, which is the upper value.
- Status: answered yes on 2026-12-03. Applied: The floor of 60 is counted per guide chapter once the chapters are signed (TD-07). Until then the budget keeps the per-set figure, which is the upper value.

**OQ-GL-14.** The two tournament replays (the hold game and the 1080p source-tier game) have no clock map and no possession cut: the per-game pipeline has not run on them. Four timing sets, the substitution set and the 1080p jersey windows use the source-tier game. Run the pipeline on both replays now (no detector, the same OCR and play-by-play cut as for the other 34 recordings)?

- Recommended: Yes, before the first timing label. Until then those sets are drawn on the three core games and the replay windows are drawn over the whole recording.
- Status: answered yes on 2026-12-03, with to-do TD-14. Applied: The sets that need G17 are drawn on the core games until the pipeline has run; the hold-game schedule waits for it.

**OQ-GL-15.** The officials set asks 125 calls on the three core games in assumed shares of four call kinds. The play-by-play of those games holds 122 candidates: 57 fouls followed by free throws, 39 without, 22 violations and 4 offensive fouls (12 were asked). Take the calls in their natural shares, or add a fourth game?

- Recommended: Natural shares, and add G05 for the calls only if the set is labelled at all (it waits for the officials' manual, OQ-S5 of sets_state). Offensive fouls are reported, never gated: three games hold four.
- Status: answered yes on 2026-12-03. Applied: GS-STA-06 takes the calls in their natural shares; offensive fouls are reported, never gated.

**OQ-GL-16.** The three set files carry their own open questions: OQ-V1 to OQ-V6 (sets_vision), OQ-S1 to OQ-S7 (sets_state) and OQ-T1 to OQ-T12 (sets_tactics). Each has a recommended answer. Shall they be answered in one sitting with the questions above?

- Recommended: Yes: 25 short answers beside the ones above. The ones that move hours are OQ-GL-1 (dense identity set), OQ-GL-10 (weekly rate), OQ-GL-11 and OQ-V1 (clock and box counts), OQ-S1 (control-state sample) and OQ-T3 (one focal player per possession).
- Status: answered yes on 2026-12-03. Applied: The 25 answers are recorded in the set files (status, answered, applied). Two questions were opened by the review of 4 Dec (OQ-V7, OQ-V8).

**OQ-GL-17.** Decision D19 and R-VA-11 ask a held-out game register at registry/holdout_games.csv, which is in the public repo. This pack keeps the game list private: the repo holds codes G01 to G17 only. A public register of the eight registered games would give the gold games away. Where does the register live?

- Recommended: Private, beside the manifests. The repo gets its counts per season (results/gold_test/sampler.json holds them) and the hash of the register. The path in R-VA-11 is changed (follow-up FU-27).
- Status: answered yes on 2026-12-03. Applied: The register is private, beside the manifests; the repo holds counts per season (results/gold_test/sampler.json). Follow-up FU-27 changes the path in R-VA-11.

**OQ-GL-18.** The labelling guide (docs/data/gold_v1_guide.md) is a draft. It makes your turnover rules general and adds a chapter per set, each with points for you to confirm. No label counts until its chapter has your sign-off (R-HR-15). In which order do you want to review it?

- Recommended: The general rules, the anchor-frame table and the first five chapters in labelling order (turnovers, floor points, game clock, jersey numbers, substitutions) before the first label: about 30 minutes of reading. Every other chapter when its set opens.
- Status: answered yes on 2026-12-03, with to-do TD-07. Applied: The reading order is the labelling order of 0.1.1: general rules, anchor table, then floor points, person boxes, track clips, named-spot shot check, turnovers. The review of 4 Dec added points to confirm (anchors of the screen, the live turnover and the release; team control; the loose box).

**OQ-GL-19.** Phase gate P0.9 asks that the labelling tool is chosen. Proposal: keep your local review tool for everything reviewed by clip (with frame stepping, a blind mode and the time per item added) and add CVAT, hosted on your Mac, for boxes, tracks and points only. Licensed video never leaves the machine. Agree?

- Recommended: Yes. The first four sets of the order need the review tool for three of them and CVAT for one (floor points).
- Status: answered yes on 2026-12-03, with to-do TD-11. Applied: protocol.tools. The text of the question undercounted: of the first seven sets of the 0.1.1 order four need CVAT (floor points, person boxes, track clips, jersey windows), so CVAT is needed from the first label.

**OQ-GL-20.** The build accepts a parameter only when the lower end of its 95 % interval meets the target itself, with games as the sampling unit, on held-out games (MISSION, 4 Dec). Gold-v1 cannot show that for any layer: three core games give at most 50 effective labels across games; the 95 % tier needs at least 4 games for a system with no error at all and 12 at this pack's policy, the 99 % tier 18 and 62. How should a layer be accepted?

- Recommended: In two readings, both printed. (1) Within gold, as this plan sizes it: a statement about the gold games at the target minus the tolerance. (2) The build rule, read where truth costs no label and many games exist: the score, fouls, shot locations, lineups and steals of the play-by-play on every held-out game with video. Where neither can show the target the parameter is printed as not shown, with the games it needs. Do not grow the hand-labelled gold to 18 or 62 games now; decide after M1 which sets get more games.
- Status: **open** since 2026-12-04.

**OQ-GL-21.** Two full games at a true 59.94 frames a second are being added to the pool. No recording met the identity pack's standard before. Which role do they get?

- Recommended: One becomes a gold game for the sets where the frame rate decides (jersey windows, dense identity, every stepped time mark: one frame is 17 ms instead of 33), the other joins the training games. Until you decide both are training games and no number on them is called held-out.
- Status: answered yes on 2026-12-11 ("yes to all recommended"), with to-do TD-15. Applied: One each (the owner-answers record of 11 Dec 2026 in docs/decisions; the lead assigned which). The 59.94 fps recording of a Michigan State home game is held out: G37, role frame_rate_tier. It shows the game that is G05, so the register gains a recording (25) and no game (24). The 59.94 fps recording of a game of two other teams is a training game of the development pool: G38 (13 development recordings: 5 holdout, 8 training). Both are coded after G36; no earlier code changed. No label set draws from G37 yet and no hour is added to either schedule: the yes makes it a gold game for the frame-critical sets, and which parts are labelled on it is to-do TD-15.

**OQ-GL-22.** The one frozen clip of milestone M0 (120 s) lies on G05, an extra game of gold: the detector and tracker bake-offs of M0 ran on it (versioning.holdout_log HL-01). Under the build rule G05 is then not unseen for L1 to L3.

- Recommended: Keep G05 in gold for the sets where no model was chosen on it (screens, tactics, shot type). For L1 to L3 make the M0 choices again on a holdout game of the development pool, which the architecture asks anyway; until that is done the L1 to L3 numbers are printed without G05.
- Status: **open** since 2026-12-04.

**OQ-GL-23.** You accepted OQ-GL-12 on 3 Dec: the shot-type set (GS-VIS-11, 5.73 h) at order 17, outside the minimum schedule. The records stand that way. The build that started that day reads the live-play part of the set (which frames are live main-camera play: 2,315 sampled instants, 3.2 h) as the L0 truth. Two plans. (a) As you accepted: the minimum schedule is 16 sets, 54.24 h active, 66.6 h on the clock, 33 weeks at 2 h a week. The shot-type set is finished in week 37 of the full plan. Until then L0 has no hand-checked number and is read on the scorebug clock alone. (b) The set third, after the person boxes, and inside the minimum schedule: 17 sets, 59.97 h active, 73.5 h on the clock, 37 weeks. The L0 sample is finished in week 9; the track clips and the shot check move back by about three and a half weeks (to weeks 10 and 11). Move it?

- Recommended: Yes, plan (b): its 2,315 sampled instants are the only hand-checked sample of L0, and its replay part (2.1 h) is what the live-state pack waits for. It adds 5.73 h of his time (about three and a half weeks at 2 h) to the minimum schedule. Until you say yes the set stays at order 17 and outside the minimum schedule.
- Status: **open** since 2026-12-04.

**OQ-GL-24.** The game clock is in the 99 % tier. The G5 table asks 99 % and the row 99.5 % within 0.1 s. The draw of 2,416 instants on twelve games is worth 1,072 effective instants, because run lengths differ widely and an error lasts a run: a pass can say 98.75 %, not 99 %. Accept that reading inside gold?

- Recommended: Yes for now. The clock is also checked against the play-by-play at every scoring event on all 33 games with a clock map, without any label; that check, with games as the unit, is the one that can carry the 99 % tier. Change the draw (every k-th second) only if the first batch shows that an error does not last a whole run (TD-03).
- Status: **open** since 2026-12-04.

### Questions of the vision sets

**OQ-V1.** G1 is the costliest vision set: 3,672 player boxes (7.1 h of drawing) because the "at most 0.5 % of players lost" row needs a bound at 99 %. With the bound at 98.5 % the recall row sets the size: 1,833 boxes on 367 frames, 5.0 h for the whole set instead of 9.5 h.

- Recommended: Label the first 367 frames, which is enough for recall and for the 98.5 % bound, and time them. Add the other 368 only if the first run of the person filter sits near its limit.
- Status: answered yes on 2026-12-03, with to-do TD-05. Applied: GS-VIS-01 is two stages since 0.1.1. Stage 1 (367 frames, 5.0 h) is what both schedules count; stage 2 (368 frames, 4.5 h) waits for its trigger. What stage 1 leaves short in the team and pose sets is OQ-V8.

**OQ-V2.** No box, point or class pre-label has been measured, so every hour in this file assumes you draw and key everything yourself. The build freeze forbids running a detector on video. May a public person detector (not the system under test) propose boxes for you to correct, once the freeze allows it?

- Recommended: Yes, after a 30-frame blind pilot, and always with your own count of players keyed first. It would cut the box sets by about a third (G1 from 9.5 h to about 5.8 h).
- Status: answered yes on 2026-12-03, with to-do TD-06. Applied: The freeze was lifted on 3 Dec 2026. GS-VIS-01 pre_label allows proposals of a public detector that is not, and shares no weights with, the detector of the pipeline. The hours stay without pre-labels until the pilot has passed (stage 1 would fall from 5.0 h to about 3.3 h).

**OQ-V3.** R-CG-03 has two limits. 294 floor-point frames (1.5 h of landmarks) meet the policy for the 90th-percentile limit. The median limit at the same strictness needs 616 frames (3.1 h).

- Recommended: Keep 294. With evenly scattered errors the two limits are nearly one statement, and the 294 frames test the tighter side.
- Status: answered yes on 2026-12-03. Applied: GS-VIS-09 keeps 294 frames.

**OQ-V4.** R-ID-16 (appearance cards) asks agreement on protective equipment, which you ruled out on 11 Nov. The identity pack records the row as dropped; the live requirements still carry it.

- Recommended: Drop the row and cut GS-VIS-06. Until then the set labels clothing only (shoes, headband, tights) and is last in the order.
- Status: answered yes on 2026-12-03. Applied: GS-VIS-06 is dropped (core set_index dropped, cut CUT-02 applied): no label is made and no schedule counts it. Its record stays until the keeper removes R-ID-16 (FU-17).

**OQ-V5.** Two rows ask a plain zero that three games cannot show: non-players on the floor counted as players (R-DT-17: about 45 dead-ball stretches, bound 3.8 %) and replay recall of 99 % (R-SR-10: needs 299 replays with none missed, six games).

- Recommended: Accept the bound for R-DT-17 and the six-game replay census for R-SR-10 (2.1 h).
- Status: answered yes on 2026-12-03. Applied: R-DT-17 is read with its bound. The six-game replay census stands and R-SR-10 is read on it as accepted: none missed, and 299 segments are needed for that to show 99 % (the census holds about 300). The 98 % row R-VI-04 rides on the same census and the same zero, as in the pack he said yes to. The review of 4 Dec holds that a row which names a share should not be a zero rule; that is put to him as OQ-V7 and changes nothing until he answers.

**OQ-V6.** No record sizes the labels of the hold game G04. Every vision set excludes it.

- Recommended: Label on G04 the gate parts only, at one third of the core counts per set (one game of three), after gold-v1.0 is frozen: about 9 h for the vision sets without the dense identity tracks.
- Status: answered yes on 2026-12-03, with to-do TD-14. Applied: core budget.schedules.hold_game holds the hours, computed from the gate parts of the records. The records still leave G04 out of gold-v1.0: its labels are a sealed manifest of their own.

**OQ-V7.** Replay recall. You accepted on 3 Dec (OQ-V5) that R-SR-10, which asks 99 %, is read as "none missed" on the replay census of six games, about 300 segments (299 are needed). R-VI-04, which asks 98 %, is read by the same zero. The records stand that way. The review of 4 Dec found a cost: a system that is exactly as good as the row asks misses none of 299 in only 5 % of runs, so the rule fails a system that meets the row 19 times in 20. Three ways to read the rows. (a) As now: none missed of 300; a pass shows 99 %. (b) As shares at the policy of this pack (bound within 1 point for 99 %, within 2 for 98 %): 1,018 segments, about 20 games, and 507, about ten. (c) As shares on the same 300 segments with looser bounds: 99 % shown as "above 96.5 %" (a tolerance of 2.5 points against the cap of 1 point; 252 segments needed) and 98 % shown as "above 95 %" (3 points against a cap of 2; 255 needed). Way (c) costs no label and a system at the target passes it 8 times in 10, but a pass then shows less than it does today.

- Recommended: Way (c): keep the six-game census (2.1 h) and read the rows as shares with the bounds 300 segments support. The second rule of R-VI-04, no event created from a replay, stays a true zero. Go to more games only if a replayed basket is ever scored twice in a full-game run. Until you say yes the zero rule of OQ-V5 stands and nothing in the records is changed.
- Status: **open** since 2026-12-04.

**OQ-V8.** Your yes to the first 367 box frames (OQ-V1) also changes two sets that read those boxes, which the question did not say. Team assignment (G2) asks 3,054 boxes and 1,011 per jersey pairing; 367 frames give 1,835 and about 611. The pose set asks 405 player-frames in every orientation slice; 367 frames give about 250 in the common slices.

- Recommended: Accept the looser readings for the first pass: G2 shown as "above 97.6 %" overall and "above 93 %" per pairing instead of 98 % and 94 %, common pose slices at 93 % instead of 94 %. Label stage 2 (4.5 h, with 0.6 h of slice keys) only if the first model run lands inside those gaps.
- Status: **open** since 2026-12-04.

### Questions of the state sets

**OQ-S1.** The gold-v1 text asks that every possession of the three core games is labelled for control state: about 402 possessions, 6.3 h. A seeded sample of 113 possessions (1.8 h) already meets both G6 targets under the pass rule.

- Recommended: Label the 113. The census would only move the bound from 0.85 to 0.876. The census stays where it is cheap: makes, whistles, turnovers.
- Status: answered yes on 2026-12-03. Applied: GS-STA-04 labels 113 sampled possessions.

**OQ-S2.** R-SY-02 says median 1.0 s and 95th percentile 3.0 s on 100 events. The G5 gate table says 98 % of events within 1 s. 100 events can show neither. 558 marked events (361 new marks, 1.2 h) settle the gate table and with it both limits of the row; 207 (0.4 h) would settle the 95th percentile only.

- Recommended: Take the 558 and read G5 by the gate table. The frames are also the timing gold that every latency figure cites.
- Status: answered yes on 2026-12-03. Applied: GS-STA-02 takes the 558 events and G5 is read by the gate table.

**OQ-S3.** The lineup row R-SY-16 asks 98 % of possessions. A wrong lineup lasts a whole stint, so the test has one data point per substitution window: 35 per game. Seven games (2.0 h) can show a bound of 0.95, not 0.96; the policy bound needs about 15 games.

- Recommended: Accept seven games. Do two first (G01 and the 1080p replay, 0.6 h): they give the substitution lag that the identity pack waits for.
- Status: answered yes on 2026-12-03. Applied: GS-STA-08 keeps seven games; stage 1 is one core game and the 1080p replay.

**OQ-S4.** Whistles are searched only while the game clock is stopped (and 3 s before each stop), about 100 windows per game, instead of listening to whole games. This rests on the rule that a referee's whistle makes the ball dead.

- Recommended: Yes. It cuts the work from about 5 h to 1.3 h. The session lists sounds it finds outside the windows as "look again"; their count is reported.
- Status: answered yes on 2026-12-03. Applied: GS-STA-05 searches whistles in the dead-ball windows only.

**OQ-S5.** The officials set (GS-STA-06, 3.6 h, not in the minimum) needs the officials' manual for roles, primary areas and rotations, which we do not have. One row asks a referee expert; staff are excluded. Block or charge calls: the row names 100, seven games hold about 35.

- Recommended: Label nothing of GS-STA-06 until the manual chapter is in the guide. Then start with the 125 call items, which reuse 86 calls of the whistle set. Accept 35 block or charge calls, reported with their interval.
- Status: answered yes on 2026-12-03, with to-do TD-13. Applied: Nothing of GS-STA-06 is labelled until the officials' manual chapter is in the guide.

**OQ-S6.** A hand transcript of commentary (R-AU-01, a Should row) costs about 1 h for 58 short utterances; the row names 10 minutes per source, which would be about 2 h.

- Recommended: Keep the 58 utterances and do them last, or drop the row until commentary is used by a model.
- Status: answered yes on 2026-12-03. Applied: The 58 utterances stay, last in the set; cut CUT-03 drops them first if hours run short.

**OQ-S7.** No record sizes the state labels of the hold game G04.

- Recommended: After gold-v1.0 is frozen, label on G04 the gate parts only at the per-game counts: about 200 clock instants, 52 makes, 100 dead-ball windows, 38 possessions, 63 crossings, 186 play-by-play events, 35 substitution windows: about 3 h.
- Status: answered yes on 2026-12-03, with to-do TD-14. Applied: core budget.schedules.hold_game holds the hours; the labels wait for the freeze of gold-v1.0 and for the pipeline run on G04.

### Questions of the tactics sets

**OQ-T1.** The possession census (GS-TAC-08, one quick look at every possession of five games, 3.6 h) gives the where-to-look keys that six later tactics sets draw from. Do it right after the screens tagging, before the other tactics sets?

- Recommended: Yes. The order of the index already puts it at 19, right after the screens.
- Status: answered yes on 2026-12-03. Applied: The possession census is order 20, right after the screens (order 19).

**OQ-T2.** Turnovers: 40 items of gold v0 were decided by the session alone and 25 exhibition items rest on captions. Confirm the 40 and redo all 25?

- Recommended: Yes. It is 65 items, about 55 minutes, and it finishes the only gold that exists.
- Status: answered yes on 2026-12-03, with to-do TD-09. Applied: GS-TAC-01 keeps both steps (65 items, about 55 minutes). Since 0.1.1 the 40 session-resolved items are labelled blind, without the session's answer (finding GP-01): the yes was given to a confirmation with the answer shown, which the plan's own pre-label rule forbids for 30 of the 40.

**OQ-T3.** Cuts, relocations and help actions: tag one focal player per possession, drawn by the tool, instead of all ten players?

- Recommended: Yes. Everything of the focal player is tagged, so recall and precision can still be read. All ten would cost four to five times more.
- Status: answered yes on 2026-12-03. Applied: GS-TAC-03 tags one focal player per possession (167 focal players).

**OQ-T4.** Many rows name 100, 200 or 300 labels. The first stage takes 86 to 135 (a tolerance of 0.10 instead of about 0.06). Accept that for the first stage?

- Recommended: Yes. Each record prices the step up to the named number.
- Status: answered yes on 2026-12-03. Applied: The first stage of every class set takes 86 to 135 labels; each record prices the step up.

**OQ-T5.** Rows that ask "at least 50 per cut, primitive or family": no class reaches 125 on five games except perhaps closeouts and post-ups. Score pooled groups and report the classes?

- Recommended: Yes. A class is scored alone from 125 instances; below that it is listed with its interval.
- Status: answered yes on 2026-12-03. Applied: Pooled groups are scored; a class is scored alone from 125 instances.

**OQ-T6.** Sets, zones and presses are labelled by public coaching names only. The pick list is frozen after the first 40 chances. Agree?

- Recommended: Yes. MSU's own call names need staff, who are excluded for now.
- Status: answered yes on 2026-12-03. Applied: Public coaching names only; the pick list is frozen after the first 40 chances.

**OQ-T7.** Switches are labelled clean or late. Hard against soft was left open until MSU staff agree on its meaning (owner decision of 25 Oct, OD-6). Agree?

- Recommended: Yes.
- Status: answered yes on 2026-12-03. Applied: Switches are labelled clean or late, and nothing else. Hard against soft is dropped from gold-v1, not left open: it waited for MSU staff, and no gold sample may depend on staff (OD-GL-4). It comes back only if the owner writes a film rule for it himself.

**OQ-T8.** A mismatch needs a rule that film can apply. Proposal: the two players are in position groups two apart on the public roster, or their listed heights differ by 0.10 m or more. Agree?

- Recommended: Yes. The rule is written into the guide; the two mismatch rows are reported, not scored.
- Status: answered yes on 2026-12-03. Applied: The mismatch rule is in the guide; the two mismatch rows are reported, not scored.

**OQ-T9.** Three timing rows ask 80 to 100 ms, which is two to three frames. One hand mark is good to one frame. Mark every such frame twice, blind (GS-TAC-13, 1.25 h for the second marks)?

- Recommended: Yes. Without the second mark the rows cannot be read at all.
- Status: answered yes on 2026-12-03. Applied: Every timing frame of GS-TAC-13 is marked twice, blind.

**OQ-T10.** Fakes, lobs, deflections, dribble-move types, scheme changes and presses are rare. Scoring them needs 500 to 700 more possessions looked through, each. Leave them as reported numbers until a detector exists or more games are in gold?

- Recommended: Yes.
- Status: answered yes on 2026-12-03. Applied: Rare events are reported on what five games hold.

**OQ-T11.** Bench counts on 6 games instead of the 20 the row names, and the whole bench and coach set (GS-TAC-14) dropped first if hours run short?

- Recommended: Yes. It is the first cut of the cut list.
- Status: answered yes on 2026-12-03. Applied: Bench counts on six games; GS-TAC-14 is cut CUT-01, the first of the cut list.

**OQ-T12.** The assist audit (R-DQ-17) compares credited assists with what the film shows. That needs a video rule for an assist, written before the first basket is keyed. Write it now?

- Recommended: Yes. The guide carries a proposal for you to correct.
- Status: answered yes on 2026-12-03, with to-do TD-10. Applied: The guide carries one video rule for an assist (the pass created the shot; the dribble count is a help, not the rule). It waits for his correction before the first basket is keyed.

## 18. Follow-up edits outside this page

A row whose named sample the statistics do not support keeps its target. What changes is the sample it names and the way a pass is read. Every proposed wording below is for the keeper pass of the live requirements; the numbers come from the set that serves the row (n.named_n of its record, re-run by the lint).

**Live requirements (for the keeper pass).**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-01 | gold-v1 definition (detection and tracking section) | 3 games and 1 unseen game; 2,000 player-frames; 200 frames of floor points; every possession of the 3 games labelled | Gold-v1 is the label sets of config/gold_v1: 3 core games, 1 hold game, 3 extra games, 9 clock-only games and 1 source-tier replay. Each set states its labels, its clusters and the bound it supports. | each round number was examined: 2,000 player-frames cannot show a swap, 200 floor frames fall short of the gate tolerance, and every possession is more than G6 needs (statistics.round_numbers_examined) | OQ-GL-3 |
| FU-02 | gate tables G1 to G8 | a target with no pass rule | A gate passes when the one-sided 95 % lower bound is at or above the target minus min(1 - target, 0.05). The point estimate and the gold version are printed beside it. | with no tolerance a system exactly at its target passes in 5 % of runs | OQ-GL-2 |
| FU-03 | R-ID-01 and the identity sample of the gold-v1 definition | 0 swaps on 2,000 player-frames | 0 swap events on hand-verified tracks of 6 games x 25 clock minutes, reported with the main-camera minutes that count (about 121) and the bound they give (1.0 swap events per game at 119.8 minutes). The 1,862 player-frames balanced over the seven slices carry the coverage per slice only. | a sparse frame sample hits a 2-frame swap with probability 0.2 % | OQ-GL-1 |
| FU-04 | R-ID-02, exceptions column | n >= 200 per orientation slice | 405 player-frames per slice for the recall gate; 266 per slice for identity coverage; the on-the-floor slice is reported with its interval (about 60 exist on three games). | 200 per slice support a tolerance of 4.6 points at 0.97, not the 3 the gate has |  |
| FU-05 | R-CG-03 | >= 200 frames from >= 3 arenas | 294 frames from the three core games. The 90th-percentile limit is the gate; the median and the figure per arena are reported with their intervals. | 200 frames support 6.3 points on the 90th-percentile limit; the median at the same strictness would need 616 | OQ-V3 of sets_vision |
| FU-06 | R-SR-01 and the G5 gate table | the row says 99.5 % of frames within 0.1 s; the gate table says clock exact >= 99 % | One wording: 99.5 % of sampled clock instants within 0.1 s, shown with the lower bound at 98.75 % on 2,416 instants of twelve games (1,072 effective instants; 99 % as a bound needs 2,040). | the two texts differ, and a label per frame is neither possible nor needed | OQ-GL-11 |
| FU-07 | R-SY-02 and the G5 gate table | the row says median 1.0 s and 95th percentile 3.0 s on 100 events of game 1; the gate table says 98 % within 1 s | Gate: 98 % of 558 marked events within 1.0 s, lower bound at 0.96, on the three core games and the source-tier replay. The median and the 95th percentile are reported. | 100 events can show neither reading | OQ-S2 of sets_state |
| FU-08 | R-MB-04, R-VA-10, R-SY-02, R-CO-02, R-PC-23 and decision K07 | labels on "game 1" and "game 2" (the two tournament replays) | the three core games and the source-tier replay | one of the two replays is the unseen hold game and cannot carry development labels | OQ-GL-4 |
| FU-10 | R-ST-10 and the journals of five grammar files | at least 50 instances per class from at least 5 games | A class is scored on its own from 125 instances. Below that it is reported with its interval. Rare classes are pooled into the groups the set names. | 50 instances can show a failure, not a pass (tolerance 0.152) | OQ-T5 of sets_tactics |
| FU-12 | R-HR-06 | 5 % of past items are shown again blind | the larger of 5 % and 60 items per guide chapter | 59 re-shows with no disagreement are the fewest that bound self-agreement at 95 % | OQ-GL-13 |
| FU-13 | R-HR-10, R-HR-14, R-RF-14, R-MD-27 and the defense grammar | kappa between two labellers or two coaches (0.75, 0.6) | the owner's agreement with himself on blind re-shows and his agreement with the session's blind labels, on at least 100 shared items; 0.80 for labels a gate reads, 0.75 elsewhere | there is one human labeller | OQ-GL-7 |
| FU-14 | R-SY-16 | 98 % of possessions of the pilot games | 98 % of substitution stints on seven games (259 stints), shown with the lower bound at 0.95 | a wrong lineup lasts a whole stint, so the test has one data point per stint | OQ-S3 of sets_state |
| FU-15 | R-DT-17 | 0 non-players counted as players | 0 of the non-players on the floor in about 45 dead-ball stretches of the core games; the row is reported with the bound of 3.8 % | a plain zero has no meaning without its exposure | OQ-V5 of sets_vision |
| FU-16 | R-VI-04 and R-SR-10 | >= 98 % of replay segments found; replay recall >= 99 % | only if the owner says yes to OQ-V7: shares on the 300 replay segments of six games, 98 % shown with the lower bound at 95 %, 99 % with the bound at 96.5 %; no event created from a replay stays a zero. Until then the rows are read as he accepted on 3 Dec (OQ-V5): none missed on the six-game census | both rows name a share: read as "0 missed" a system exactly at the target passes in 5 % of runs. At the policy tolerance they need 507 and 1,018 segments | OQ-V7 of sets_vision |
| FU-17 | R-ID-16 | appearance cards with protective equipment | drop the row | the owner ruled protective equipment out on 11 Nov 2026 | OQ-V4 of sets_vision |
| FU-18 | R-CO-01, R-CO-02 and R-CO-03 | limits of 80 to 100 ms on 100 or 200 hand labels | 125 items each; every time is the mean of two blind marks | 80 ms is 2.4 frames at 30 frames per second; one mark is good to one frame | OQ-T9 of sets_tactics |
| FU-19 | gate targets "calibrated on the first three labelled games" and the journals of the screens, composition, transition and defense grammar | a value is fitted on gold | fitted on the training games of the development pool and labelled by the same guide; pass marks judged on its holdout games; checked on gold | gold is never tuned on (R-HR-07) |  |
| FU-20 | R-ST-05 and R-ST-13 | 300 MSU chances; top-1 at least 80 %; a gain of 3 points | 125 chances first, read with the lower bound at 0.70. The 3 points of R-ST-13 are reported: 300 chances can show 5.6 points at best. | as a point rule 300 chances pass a matcher at exactly 80 % in 53 % of runs | OQ-T4 of sets_tactics |
| FU-21 | R-RF-08 | 100 block or charge calls with the arc distance to 0.15 m | 35 calls from seven games, reported with their interval | the feed does not code these calls, and a clicked point is good to about 0.1 m | OQ-S5 of sets_state |
| FU-22 | R-EV-24, R-EV-25, R-DF-05, R-DF-12, R-DF-18 and the 200 possessions of the transition rows | named counts of rare events (200 fakes, 100 lobs, changes of scheme, presses, breaks) | reported on what five games hold, until a detector exists or more games are in gold | such events cannot be drawn at will: each would need 500 to 700 more possessions looked through | OQ-T10 of sets_tactics |
| FU-27 | R-VA-11 and decision D19 | the held-out register is registry/holdout_games.csv | the register is private, beside the manifests; the repo holds its counts per season and its hash | a public register gives the gold games away | OQ-GL-17 |
| FU-32 | detection rows (L2 of docs/build/MISSION.md) | the build scores the rim as a detection class; no requirement row names it | a row: rim recall and precision in the image, target 0.95, on the 294 rim marks of GS-VIS-09 | ball height and the shot arc later rest on the rim being found; the labels exist from order 1 |  |
| FU-33 | movement fingerprint rows (M6 of docs/build/MISSION.md) | no row asks how often the key moments of a jump shot (dip, set point, take-off, release, landing) are right, nor the pose error at the release | a row: each key moment within 2 frames on 90 % of 86 marked jump shots; pose error per joint reported in torso lengths on 30 shots | stream D cannot state the error of a fingerprint feature without it; GS-VIS-08 carries the labels |  |

**Decision records.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-09 | K04 and R-DF-16 | fine coverages are shown once accuracy is at least 75 % on 300 screens from 5 games | once the one-sided 95 % lower bound of fine-coverage accuracy on the 300 screens is at or above 0.65. Fine classes are reported one by one and never gated one by one. | as a point rule a classifier at exactly 75 % passes in 53 % of runs | OQ-GL-5 |
| FU-11 | K16 and R-DF-08 | reaction onset checked on 100 labels | 125 labels, each onset marked twice, blind | 100 fall just short of the class tolerance, and one mark is good to one frame only | OQ-T9 of sets_tactics |

**Other baselines of the repo.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-23 | config/identity_pack.yaml gold_sample | at least 5 games; at least 20 crossings per game; ShotTracker ids replace hand labels if staff share them | 6 games x 25 clock minutes (only main-camera minutes that are not excluded count: about 121); 33 crossings per game (R-ID-06 at 0.95 needs 188 after exclusions); the ShotTracker sentence removed | 5 x 20 minutes bound the rate at 1.2 swap events per game, and 6 x 20 clock minutes at 1.18 once the 15 % on other cameras are left out; staff data are excluded (OD-GL-4) |  |
| FU-24 | config/state_machine.yaml, shot-clock status | the value off is written without quotes, so YAML reads it as false | quote it | the lint of this pack has to normalise it |  |
| FU-25 | config/movement_grammar/screens.yaml | 11 of the 35 screen types of the owner's tool have no item of that name (slot, horns, pistol, empty, logo, gortat, zoom, chin, floppy, gut, runner) | add the items, or map each to the item that covers it | the tags are the truth the grammar is checked against (enums.maps.screen_type_to_grammar) |  |
| FU-34 | config/views (review_item, variant_instant, label_units) | the frame page is a crop strip with one confirm key and the event page loops a clip with answer keys: neither takes a stepped frame mark or a pixel click | add two elements to review_item: frame_mark (step one frame, store the frame index per named moment) and point_click (a pixel point on the full frame, players allowed, no face crop); map the frame and event units of GS-VIS-07 and GS-VIS-08 to them | until then five sets go to CVAT (protocol.tools.by_set) | OQ-GL-19 |
| FU-35 | config/state_machine.yaml (note on team control) and config/movement_grammar/ball_actions.yaml (gold v0 note) | the state machine note says team control ends with a loose ball; the grammar calls gold v0 "202 reviewed turnovers" | team control by NCAA rule 4-9: it lasts through a fumble, a deflected pass and an interrupted dribble; gold v0 is 146 items reviewed by the owner and 56 resolved by the session | the guide and GS-STA-04 follow rule 4-9 since 0.1.1; other packs must not treat the 56 as owner-reviewed |  |

**This repo.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-26 | config/gold_v1 records | several parts are sized from assumed event rates; the pool showed other counts (about 210 dead-ball windows, not 400; 122 call candidates; 58 turnover rows; 62 free-throw trips) | re-size those parts to the counts found before the manifests are registered. Pack 0.1.1 re-sized the parts the review named (clock design effect, crossings, single items, replay census, turnover recall); eight parts are still listed short in results/gold_test/sampler.json | results/gold_test/README.md section 2 |  |
| FU-28 | results/w3_intake/made_basket_lag.md | names a video file and a provider game id | replace both by a game code | hygiene; the file is older than this pack and was not edited by it |  |
| FU-29 | config/gold_v1/sets_tactics.yaml | 83 fields are typed as code with their values in text | move the lists to core.enums, as was done for the vision and state files | the lint cannot hold a list that is text |  |
| FU-36 | the frozen M0 clip list of the vision stream (private) and docs/build | the one frozen clip lies on the gold game G05; detector and tracker choices of M0 were made on it | make the M0 choices again on a holdout game of the development pool (G25 to G29) and run sampler.py --leak-check on every clip list before it is frozen | versioning.holdout_log HL-01; the build rule asks games never used to choose a model | OQ-GL-22 |
| FU-37 | docs/build/ARCHITECTURE.md section 4.1 | gold is described as 735 stills with boxes on all; the development pool is "all 19 recordings outside every gold-v1 code", split 12 and 7 as a proposal (section 4.1 and row P14) | boxes on the first 367 stills (stage 1), the rest on a trigger. The development pool is the 12 recordings that hold no gold item of any version: 7 of the 19 hold frozen gold v0 turnover items (R-VA-17) and are held-out interim games (G18 to G24). The split is drawn by the gold sampler: holdout G25 to G29 (three home, one away, one neutral; three venues), training G30 to G36. The page must name the smaller pool, and its bake-off rows that ask clips from holdout games (5 at most) and from training games (6 or more) fit it; no neutral game is among the training games. Since pack 0.1.2 the page must also name the two 59.94 fps recordings by role: G38 is an eighth training game (13 development recordings), and G37 is held out and shows the gold game G05, so no bake-off, tuning or training clip may come from it | the owner took the first 367 frames (OQ-V1); gold v0 is registered and frozen gold, so its games cannot be development games; the split is in the private register since 0.1.1; the owner gave the two 59.94 fps recordings their roles on 11 Dec 2026 (OQ-GL-21) |  |
| FU-38 | tests and tools of the build streams | nothing checks a clip or training manifest against the register | every stream calls tools/specgen/gold/sampler.py --leak-check on its clip, training and bake-off lists and keeps the printed codes in its run record. A list checked against the first split of 4 Dec is checked again: 7 recordings it called development games are held-out interim games (versioning.holdout_log HL-02) | ACC-GL-9 at game level; the check exists since 0.1.1 |  |

**Tools and pipeline.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-30 | the local review tool and CVAT | no frame stepping, no blind mode, no time per item; CVAT is not installed | add the three to the review tool; install CVAT locally; enter both licences in the licence register before the first label | protocol.tools.requirements; R-HR-14 | OQ-GL-19 |
| FU-31 | the per-game pipeline | the two tournament replays have no clock map and no possession cut | run the pipeline on both (no detector) | the hold game and the source-tier game cannot carry video times until then | OQ-GL-14 |

The full list of numbers the requirements name, 81 of them, is with each set in `docs/data/gold_v1_sets.md` ("Numbers the requirements name, examined"). The table above holds the ones that need a new wording.

## 19. Journal

**0.1.0** (2026-12-02)

- First contract of the gold-v1 labelling plan (baseline 7): seven principles, the statistics of every test (decision rules, intervals, design effects), the game pool and its split rules, the labelling protocol with the pre-label policy from the blind pilots of 11 Nov, quality control, versioning and freeze, the budget formula, and an index of 33 label sets that places every one of the 237 label-needing rows of the research inventory.
- Tooling: power.py (Wilson and Clopper-Pearson intervals, sample size for a lower-bound gate, design effects, zero-event exposure, paired differences) and gllib.py (loader and lint).
- Three worked records: the identity player-frame set (GS-VIS-04), the game-clock set (GS-STA-01) and the screens set (GS-TAC-02). The other 30 records, the sampler, the schedules and the pages are later steps.
- Integration and evidence step (same day): all 33 records are in (11 vision, 8 state, 14 tactics; 185,242 labels, 125.25 h of active time before the overlap credit). Applied from the authors' requests: role source_tier with code G17; the single-item rule for uncoded pool games; agreement kinds time_coarse and angle; the decision rule f1_pair; 36 class lists moved into core.enums, with a lint that holds the set files to them; the re-show floor scoped to a guide chapter. The order follows the dependencies between sets: the possession census comes right after the screens, and the shot-type set left the minimum schedule (no gate reads it; stills are rejected at the draw). The time blocks of the still draws are now in proportion to game time (0.25, 0.25, 0.375, 0.125): equal quarters would have needed weights, against the records' own text.
- Sampler (tools/specgen/gold/sampler.py): the game draw by the selection rule and seeded manifests for 44 parts of 23 sets and the shared list of 735 stills on the real pool; 8 parts are short and listed with the count found, 4 strata wait for P1 detections, 9 entries ride on other sets. Manifests are private; results/gold_test/sampler.json holds targets against filled, counts per game code and the hashes.
- What the pool showed against what the records assumed: a game has a median of 96 clock runs and 52 dead-ball windows on the bug (200 and 100 were assumed); the last minute with tenths gives 89 runs on twelve games, so that stratum holds 156 instants, not 360, and the rest is handed to the other strata - the draw keeps 2,042 effective instants (2,040 are asked). The three core games hold 122 call candidates (4 offensive fouls by the play-by-play), 58 turnover rows (66 assumed) and 62 free-throw trips with a make on the four timing games (65 asked). The two tournament replays have no clock map and no possession cut yet.
- Budget (gllib.py --budget; results/gold_test/budget.json): ten shared passes, one overlap credit of 0.78 h, the minimum schedule (15 sets, 56.65 h active, 69.5 h on the clock: 35 weeks at 2 h, 14 at 5 h, 7 at 10 h; gate parts alone 50.17 h) and the full plan (33 sets, 124.44 h active, 155.8 h on the clock: 78, 31 and 16 weeks), the order with what each step unlocks, and a cut list of 12 cuts and 3 reductions.
- Pages step (same day): tools/specgen/gold/gen_doc.py writes docs/data/gold_v1_plan.md (the plan for a check-in: totals, the first ten hours, the order, the games, the traceability table of every served row, the sets per area, the statistics with a worked example of clustering, quality control, freeze, truth sources, the cut list, the open questions and the follow-up edits) and docs/data/gold_v1_guide.md (the labelling guide of phase gate P0.9, a draft for the owner's review). A third page, docs/data/gold_v1_sets.md, holds the full record of every set: with all 33 records in full the plan page was 492 KB, so the plan carries each set in short (what one label is, n and why, strata, pre-label rule, seconds, hours, agreement, what exists). All three are generated from the pack and results/gold_test; --check holds the files to the pack, and a post-write check asks for every set id, acceptance id, parameter, gate, cut, pass, question and follow-up on the plan page and for every set, general rule, anchor and consistency check on the guide.
- New file config/gold_v1/guide.yaml: 14 general rules (the owner's turnover rules of 24 Oct made general: control first, offense and defense per sequence, seen apart from credited, live main-camera footage only, the final ruling, one event one item, see the outcome), the anchor frame of 16 kinds of time label, and for each of the 33 sets its rules, edge cases, examples in words and the points he must confirm. The lint holds it to the set index and to the files it cites. The design named no file for the guide text; it is kept as data so that the page is generated like the plan.
- Open questions completed: the twelve questions of the tactics author are now in sets_tactics.yaml as OQ-T1 to OQ-T12; OQ-GL-16 points at them; OQ-GL-17 (where the D19 register lives, because a public register would give away the gold games), OQ-GL-18 (the review of the guide draft) and OQ-GL-19 (the tool choice of P0.9) are new. Section follow_ups lists 31 edits outside this pack (requirement rows whose named sample the statistics do not support, each with a proposed wording; decisions; other baselines; tools), none of them applied.
- Design notes on record: gate decisions are read inside the gold games (games are strata); the statement across games is reported, not gated, because three games cap the effective n at 60. The date of this pack is 2 Dec 2026 (the lead's binding note), not the 11 Nov of the first design text.

**0.1.1** (2026-12-04)

- Review loop 1 (4 Dec 2026): three independent reviews (statistics GS, protocol GP, trace GT; 37 findings) were reproduced one by one on pack 0.1.0 and applied. One line per finding follows. The owner's "yes to all recommended" of 3 Dec 2026 is applied to all 44 questions (OD-GL-7); the build rule and the freeze lift are OD-GL-6.
- Totals before and after. Minimum schedule: 15 sets, 56.65 h active, 69.5 h on the clock (35 weeks at 2 h) -> 16 sets, 54.24 h, 66.6 h (33 weeks); with the shot-type set inside it, which waits for the owner's answer (OQ-GL-23), 17 sets, 59.97 h, 73.5 h (37 weeks). Full plan: 33 sets, 124.44 h, 155.8 h -> 32 sets, 119.84 h, 150.1 h. New lines outside both: stage-2 work 5.13 h (on a trigger), the hold game 9.95 h (11.4 h on the clock, after the freeze of gold-v1.0).
- GS-01 (applied): the zero-swap exposure counted clock minutes the set excludes. GS-VIS-04 now samples 6 x 25 clock minutes; only main-camera minutes that are not excluded count (about 121; 119.8 needed), and the measured exposure is printed beside the bound. power.zero_event_plan takes exposure_share; the lint recomputes it.
- GS-02 (applied): a clustered draw stored clusters filled over clusters available as the probability of an item. sampler.draw is now two stages (clusters at random, then items) and stores the product; the clock draw stores (runs drawn / runs) x instants / seconds of the run. The clock design effect is measured on the draw (2.254), not assumed (1.184): 2,416 instants are 1,072 effective, so the clock row is read at 98.75 %, not 99 %.
- GS-03 (applied): items forced to the front of a draw are a certainty stratum (probability 1) and the rest a random sample with its own probability; a two-phase probability is stored when the forced items were themselves drawn. The crossings of GS-STA-04 are no longer forced from the fully labelled possessions.
- GS-04 (applied): statistics.build_rule states the acceptance rule of the build beside the within-gold rule, with what each target needs in games. No gate set of gold-v1 can accept a layer under it; every pass is printed as within gold. set_index.tiers and gllib.build_rule_table give the tier and the need per set. The gap is OQ-GL-20.
- GS-05 (applied): icc_game 0.05 -> 0.06 (the measured 0.059), with icc_game_judgement 0.21 and icc_game_low 0.03 beside it; min_games_across 7 -> 9 and the lint recomputes it from the icc.
- GS-06 (applied, the replay rows excepted): a zero rule is only for a row that says 0, never or 100 %; every zero_gate names those words (row_is_literal_zero) and the lint asks for them. Two zero rules on rows that name a share became reported (period-start lineups, technical fouls linked). The replay recall rows (99 %, 98 %) keep the zero rule on the six-game census, because the owner accepted it on 3 Dec (OQ-V5): their tests name that answer (owner_decision), which the lint takes in place of the words while the question stays answered. Reading them as shares on the 300 segments with the bounds they support (96.5 %, 95 %) lowers what a pass shows; it is put to him as OQ-V7 and is not applied.
- GS-07 (applied): live-ball turnover recall is no longer read on gold v0. It is gated on 164 play-by-play turnover rows with a steal on fifteen coded games (no label) and reported on the census of the core games (32 rows). The attribution fields of gold v0 are reported as on flagged items.
- GS-08 (applied, by the second option of the finding): single gold items no longer lie on recordings without a role. Kit colours, the basket attacked and the opening tip come from the coded gold games only (16, 30 halves, 16). Gold v0 is gold too: its 202 frozen items lie on 11 recordings, 4 with a code and 7 without, and those 7 are held out as interim games (G18 to G24). The 12 recordings left are the development pool of docs/build/ARCHITECTURE.md 4.1, split by the sampler into 7 training and 5 holdout games. All 24 held-out recordings are in the register. The sampler refuses to draw a gold item on a development game and refuses a pool in which a gold v0 game is one.
- GS-09 (applied): parts that cleared their need by less than the allowed excluded share are sized to need / 0.95: 198 crossings (33 per game), 132 live-ball rows (164 exist). Person boxes of stage 1 top up from the next frames of the list. The lint holds available_n to the need after exclusions.
- GS-10 (applied): the tagging pass is 450 new tags (50 exist); the screen rate is one measured value (106 s) with the other as its check; the re-show sentences of the records cite gllib.reshow.
- GP-01 (applied): the 40 session-resolved items of gold v0 are labelled blind; the session's resolution is shown only afterwards as look again.
- GP-02 (applied): turnover pre-labels are closed: the pilot holds 22 items at confidence 85 or more, under the floor of 30. Every policy row carries pilot_items, right and opens, and the lint holds opens to the two params.
- GP-03 (applied): the error audit after a model run pairs every model-picked item with a random gold item, shows both blind without the model's value, reports the gate before and after, and never touches the hold game (versioning.error_audit).
- GP-04 (applied in this pack): team control follows NCAA rule 4-9: it lasts through a fumble, a deflected pass and an interrupted dribble; contested means no team control by Art. 4. GS-STA-04 and the guide are changed; the note in config/state_machine.yaml is follow-up FU-35.
- GP-05 (applied): the turnover chapter of the guide carries TO-S1 (the slight tip), OD-3 (a steal is credited by default), OD-4 (a muffed pass is charged to the receiver) and TO-E1 (period or game clock; a shot-clock violation is a team turnover).
- GP-06 (applied): combination values (stagger, elevator, stsb, stsa, double, ddrag, horns) are never the type of a gold tag; each screen gets its own type and the field combination names the whole (enums.screen_type_combination, maps.screen_combination_tags).
- GP-07 (applied): ice is the on-ball defender's position before the screen (field on_ball_pre), not a coverage; the coverage is read from the big and ice no longer maps to contain_drop.
- GP-08 (applied, to confirm): the screen anchor of the guide is the grammar's t_s in plain words, with lines for an unused screen, a hand-off and a slip or ghost.
- GP-09 (applied): the live-turnover anchor is marked as not settled; both frames (loss, gain) are stored and the detector is scored on the frame its own definition names.
- GP-10 (applied): one release frame for all packs (the first frame the ball is separated from the hands, t_rel of named_spots); the shot region is keyed from the last floor contact before the release (rule 5-1 Art. 5).
- GP-11 (applied, to confirm): one video rule for an assist: the pass created the shot. The dribble count is a help, not the rule (TD-10).
- GP-12 (applied): a box is loose only when one of its four edges lies more than about a hand outside the outermost visible point on that side, or a visible part is cut off.
- GP-13 (applied in this pack): label_source has session_unconfirmed; the gold v0 codes are mapped on import; defender_role has lost and double is defined; touch_start and release_kind have hand_off. The wording of config/movement_grammar/ball_actions.yaml is follow-up FU-35.
- GP-14 (applied): the development pool is drawn and registered now; every bake-off, tuning and training clip list is a manifest that sampler.py --leak-check reads at game level; no session labels or reviews the hold game (session_blind_share_hold_game 0). The first check found the M0 clip on G05 (holdout_log HL-01, OQ-GL-22).
- GT-01 (applied, the shot-type set excepted): the order follows the milestones of the build: floor points and the rim (1), person boxes stage 1 (2), track clips with timed runs (3), the play-by-play shot check (4), then turnovers, identity, ball, state and tactics. The clock set moved from order 3 to 13. The shot-type set, the L0 truth, stays at order 17 and outside the minimum schedule, where the owner put it on 3 Dec (OQ-GL-12); labelling it third and inside the minimum is put to him as OQ-GL-23 and is not applied.
- GT-02 (applied): the 25 track clips carry their own hand-verified tracks (0.53 h) and no longer wait for the dense identity set, which reuses them (overlap credit OC-2).
- GT-03 (applied): the side and region check of the play-by-play shot location is a step of its own at order 4, before M1: 86 rows opened from the play-by-play, 0.29 h.
- GT-04 (applied): the rim is marked in the image on the 294 floor-point stills (two edge clicks, 0.27 h); the missing requirement row is follow-up FU-32.
- GT-05 (applied): 86 jump shots get the dip, the set point, the take-off and the landing beside the release, and 30 of them twelve body points at the release (0.93 h, GS-VIS-08). No point of the head. The missing row is follow-up FU-33.
- GT-06 (applied): R-PL-19 and R-PL-07 are served in part (jump recall and flight time; release time); only their 3-D parts stay out of scope.
- GT-07 (applied): R-DT-08 is served in part by the 49 timed runs between painted lines, which moved from GS-TAC-13 to the track clips (order 3) and left cut CUT-04.
- GT-08 (applied in this pack): five sets whose items are pixel clicks or stepped frame marks go to CVAT (protocol.tools.by_set) and the lint asks it of every set with a pixel field. The two page elements the views catalogue lacks are follow-up FU-34.
- GT-09 (applied): the text of OQ-GL-19 is corrected: four of the first seven sets need CVAT, so it is needed from the first label (TD-11).
- GT-10 (applied): every question has a state. 19 of 19 core questions and 25 of 25 set-file questions are answered as of 3 Dec 2026, 13 of them with a to-do; the records they change are changed (first 367 box frames, GS-VIS-06 dropped, the detector pre-label rule after the freeze, the weekly rate kept at 2 h until he names it).
- GT-11 (applied): the hold-game labels have a schedule line of their own (9.95 h active, 11.4 h on the clock), computed from the gate parts of the records.
- GT-12 (applied): rules that rested on the build freeze are re-stated (status, CUT-12, the box pre-label, strata that wait for detections).
- GT-13 (applied): questions a yes cannot close are to-dos with who and what they wait for (TD-01 to TD-14); OQ-T7 is closed as clean or late only, because hard against soft waited for staff (OD-GL-4).
- New facts used. Play-by-play of 2,700 and more games (build.play_by_play): it re-sizes what play-by-play is the truth of (turnover recall, the shot check, the no-label rows) and no hand-labelled set. Two 59.94 fps games are coming (build.video_pool, OQ-GL-21). The evaluation rule of docs/build/ARCHITECTURE.md section 4 is followed: pass marks on the holdout games of the development pool, gold for the scoreboard only.
- Tooling: power.py (games_needed, acceptance_rows, kish_design_effect, effective_n_weighted, exposure_share), sampler.py (two-stage and forced-first probabilities, the interim games of gold v0, the development split, --leak-check), gllib.py (the rules above in the lint; stage-2 work, the dropped set and the hold game in the budget; build_rule_table), gen_doc.py (the pages print the tiers, the build rule, the to-dos and the state of every question).
- Independent check of the 0.1.1 change set (4 Dec 2026): two blocking findings, both repaired in this version. C1-01: the first split had left 7 recordings that hold frozen gold v0 items in the development pool (2 holdout, 5 training), because it looked at the manifests of gold-v1 only. They are interim games now; the register holds 24 recordings; the development pool is 12 (5 holdout, 7 training); the codes from G18 on changed (versioning.holdout_log HL-02); --leak-check reports an interim game as held out. C1-02: two records had been changed against answers the owner gave on 3 Dec before he was asked again. Both are back: the shot-type set at order 17 outside the minimum schedule (OQ-GL-12), and the replay recall rows as the zero rule on the six-game census (OQ-V5). The changes the review proposed are printed with their numbers in OQ-GL-23 and OQ-V7 and wait for his yes.
- Not applied here, recorded as follow-ups because the files belong to other baselines: FU-34 (views catalogue), FU-35 (state machine note, ball-actions wording), FU-36 and FU-38 (the build streams), FU-37 (architecture page), FU-23 (identity pack gold_sample).

**0.1.2** (2026-12-11)

- Owner answer of 11 Dec 2026 ("yes to all recommended"; recorded in docs/decisions; OD-GL-8): OQ-GL-21 is decided, one each. The two recordings at 59.94 fps are in the pool: 36 -> 38 recordings, which show 37 games. They took part in no draw and are coded after the last code. No code from G01 to G36 changed and every manifest hash of 0.1.1 is reproduced.
- G37, a 59.94 fps recording of a Michigan State home game, is held out: new role frame_rate_tier. It shows the game that is G05, so it is a second recording and not a new game. Register: 24 -> 25 recordings, still 24 games. D19 share of 2025-26: unchanged, 0.667 (22 of 33 games). Of 2026-27: 2 of 3 -> 2 of 4 (0.5). Its role in gold: held for the sets where one frame matters (stepped time marks, jersey windows, dense identity). No label set draws from it and no hour is added in this version; the sizing is to-do TD-15. holdout_log HL-03: the touch of HL-01 (the M0 clip on G05) is a touch of this game.
- G38, a 59.94 fps recording of a game of two other teams, is a training game of the development pool: 12 -> 13 development recordings (5 holdout games as drawn; 7 -> 8 training games).
- Per layer: the register of this pack splits games for what is read from video. The play-by-play split of the product build (stream E, by a hash of the game) is another layer and is not changed (game_pool.split_rules.d19).
- Sampler: recordings added after the draw are read from a private list with the role the owner gave. select_games takes them out of every seeded step. It refuses a recording of a held-out game, or of a holdout game of the development pool, as a training game, and a held-out recording of a development game. leak_check reports G37 as held out, with the code of its game beside it, and G38 as a training game.
- Note C2-02 of the second independent check (applied): set_index games is the number of distinct game codes of the largest part of each set in results/gold_test/sampler.json, which now writes the game codes of every row. Five values changed: GS-VIS-05 6 -> 4, GS-STA-02 4 -> 3, GS-STA-06 3 -> 7, GS-STA-07 3 -> 6, GS-TAC-13 5 -> 3. No verdict of the build-rule table changed: every set but the shot-type set stays "not shown". The lint recomputes the value (gllib.index_games).
- Note C2-03 (applied): GS-VIS-04 states its break-even. 121.1 counted minutes against 119.83 needed is a margin of 1.1 %, gone at a main-camera share of 0.841 (0.85 is assumed). The rule: the share is counted on the first 100 gold-frame draws; below 0.841 the dense part is re-sized before its first block is labelled (26 minutes per game at 0.84, 27 at 0.80, 29 at 0.75; 0.25 h of the owner per added minute per game), and "fewer than one swap event per game" is never printed on less than 119.83 measured minutes. The 26 minutes now, which the check offered as an alternative, are not taken. The lint recomputes every figure (gllib.exposure_break_even, gllib.dense_minutes_per_game).
- Hours are unchanged: minimum schedule 16 sets, 54.24 h active, 66.6 h on the clock; full plan 32 sets, 119.84 h, 150.1 h; stage 2 5.13 h; hold game 9.95 h. New in the lint: the roles, the register counts and the D19 shares are held to results/gold_test/sampler.json. Not answered by the owner on 11 Dec and still open: OQ-GL-20, OQ-GL-22, OQ-GL-23, OQ-GL-24, OQ-V7, OQ-V8.
