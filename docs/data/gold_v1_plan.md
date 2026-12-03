# Gold-v1 labelling plan

Date: 2026-12-02. Version 0.1.0. Status: proposal under the build freeze (baseline 7 of 8). A plan, not labels. Every number is an engineering proposal; each one says whether it is measured (and where), computed (and how) or assumed (and why).

This page is generated from `config/gold_v1/*.yaml` and `results/gold_test/*.json` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/doc_template.md`). Do not edit it by hand. Its sister page is the labelling guide, `docs/data/gold_v1_guide.md`.

## 0. What this page is

The gold-v1 labelling plan: the hand-labelled test sets that every acceptance test of the project reads. For each set this pack fixes which labels, how many (from the statistics of the test, not from round numbers), sampled how, labelled by whom with which tool and rules, checked how, frozen how, in what order, and how many hours of the owner's time it costs. The pack holds no label, no game key and no clip path: those stay private.

Asked by: Board of 20 Oct 2026: baseline 7 = the gold-v1 labelling plan. Phase gate P0.9 (labelling guide, tool chosen, game list); P1 starts when gold-v1 is labelled.

The rule of the plan: A test may only claim what its labels can show. Every number that a gate reads is stated with the labels behind it, the clusters they came from and the bound they support. The owner's time is the scarcest resource: a label is asked for only when a named test reads it, and the labels that open the most tests come first.

How to read it. Sections 1 and 2 are the check-in: the totals, what the first ten hours buy, the order and the games. Section 17 holds the questions that wait for Aldemir, each with a recommended answer, and section 18 the edits the plan asks of other documents. Everything between is reference: the statistics (4), the table that ties every test to its labels (5), the sets one by one (6 to 8, in short; the full records are in `docs/data/gold_v1_sets.md`), quality control (9), protocol and tools (10), the freeze (11), truth that replaces labels (12), the budget (13), the cut list (14), what the real pool showed (15) and the acceptance of the pack itself (16).

Games appear by code only (G01 to G17). Units are seconds, metres, frames and hours of Aldemir's active time.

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
| Minimum: opens G1 to G8 on the three core games | 15 | 172,141 | 56.65 | 4.38 | 69.5 | 34.8 | 13.9 | 7.0 |
| Minimum, only the parts a gate reads | 15 | - | 50.17 | - | 61.6 | 30.8 | 12.3 | 6.2 |
| Full plan: every set | 33 | 185,242 | 124.44 | 12.69 | 155.8 | 77.9 | 31.2 | 15.6 |

Active hours are Aldemir's own time with the pre-labelling the records allow and no more. Clock hours add 15 % for pauses and tool friction (`overhead_share`, measured on his turnover pass) and the blind re-show (5 % of the items, at least 60 per set). Session time is not in these figures. Of the 185,242 labels, 144,000 are player-frames of the dense identity tracks: truth read off tracks he has verified, not single decisions. The labels he makes or confirms one by one are 41,242.

Per area, before the overlap credit: vision sets 11 sets, 167,832 labels, 43.94 h; state sets 8 sets, 10,042 labels, 27.26 h; tactics sets 14 sets, 7,368 labels, 54.05 h.

### What the first ten hours buy

The first 10 clock hours are 5 weeks at 2 h a week and 2 weeks at 5 h. In the order of the plan they buy:

1. **GS-TAC-01 Turnovers (gold v0 into v1)**: finished at 2.2 clock hours. Buys: gold v0 becomes gold: the only set that exists is finished in about 55 minutes; R-EV-30: the turnover and steal attribution audit.
2. **GS-VIS-09 Floor points and court mapping error**: finished at 6.2 clock hours. Buys: G8: mapping error; every row that reads a position in metres.
3. **GS-STA-01 Game clock and scorebug**: about 43 % done at 10 clock hours (it ends at 15.1). It buys, when finished: G5 clock (R-SR-01); live_state acceptance ACC-LS-G1 on film.

Why these come first:

- Order 1: turnovers: 65 items wait for him (40 session-resolved items to confirm, 25 exhibition items to redo; about 55 minutes), then the census of the core games. It finishes the only gold that exists
- Order 2: floor points: the first 294 stills of the gold-frame list; G8 mapping, which every position row needs. A still that is a replay or a close-up is rejected with one key at the draw, so no census of camera segments has to come first
- Order 3: game clock: pre-labels exist on 33 games; G5 and the live-state acceptance

### The order, and what each step unlocks

Order 1 is labelled first. A set comes earlier when it (a) finishes a set that already exists, (b) defines the sampling frame of other sets, (c) is cheap and opens a gate that later gates need, or (d) measures an input that decides whether a costly set is worth labelling. Gate sets come before class sets. A set that rides on the items of another set comes after it (budget.passes). The table with hours, weeks and what each step unlocks is results/gold_test/budget.json, sets.

| Order | Set | Gate or phase | Minimum | Labels | Active h | Clock h so far | Week at 2 h | at 5 h | at 10 h | Unlocks |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GS-TAC-01 Turnovers (gold v0 into v1) | P2 |  | 268 | 1.40 | 2.2 | 1.1 | 0.5 | 0.2 | gold v0 becomes gold: the only set that exists is finished in about 55 minutes; R-EV-30: the turnover and steal attribution audit |
| 2 | GS-VIS-09 Floor points and court mapping error | G8 | yes | 4,961 | 3.29 | 6.2 | 3.1 | 1.2 | 0.6 | G8: mapping error; every row that reads a position in metres |
| 3 | GS-STA-01 Game clock and scorebug | G5 | yes | 3,534 | 7.44 | 15.1 | 7.6 | 3.0 | 1.5 | G5 clock (R-SR-01); live_state acceptance ACC-LS-G1 on film |
| 4 | GS-VIS-05 Jersey numbers and the readable share | G3 | yes | 755 | 6.29 | 22.9 | 11.4 | 4.6 | 2.3 | the decision on the dense identity set (OQ-GL-1); the cue profile of the identity harness (identity_pack OQ-3) |
| 5 | GS-STA-08 Substitution times and lineups from video | G3 | yes | 259 | 2.03 | 25.7 | 12.8 | 5.1 | 2.6 | the third identity input: substitution time in the feed against video (sub_window_s); R-SY-16 lineups from video |
| 6 | GS-VIS-01 Person boxes and non-player exclusion | G1 | yes | 6,296 | 9.52 | 37.1 | 18.6 | 7.4 | 3.7 | G1 recall, precision and the person filter; the boxes that GS-VIS-02 and GS-VIS-03 read |
| 7 | GS-VIS-02 Orientation slices and torso facing | G1 | yes | 2,835 | 4.36 | 42.3 | 21.2 | 8.5 | 4.2 | G1: recall in every orientation slice; the slice label that GS-VIS-04 reads for coverage per slice |
| 8 | GS-VIS-03 Team labels by jersey pairing | G2 | yes | 3,562 | 1.52 | 44.3 | 22.1 | 8.9 | 4.4 | G2 team assignment; the jersey pairing of every recording, which the game draw needs |
| 9 | GS-VIS-04 Identity player-frames | G3 | yes | 144,000 | 6.62 | 52.2 | 26.1 | 10.4 | 5.2 | G3 (zero wrong locked labels, with its exposure); the coverage target of the identity metric (OD-GL-3) |
| 10 | GS-VIS-07 Ball on sampled frames | G4 | yes | 392 | 1.31 | 53.9 | 27.0 | 10.8 | 5.4 | G4: ball recall, precision, holder and state |
| 11 | GS-VIS-08 Ball event times, touches and rim contact | G4 | yes | 588 | 4.18 | 59.1 | 29.6 | 11.8 | 5.9 | G4: event times and dribble count; the touch record of R-EV-04 |
| 12 | GS-STA-03 Make frames | G5 | yes | 273 | 0.95 | 60.4 | 30.2 | 12.1 | 6.0 | G5: make frame (R-MB-04, K07); live-state ACC-LS-G2 on film and the measured make-confirm delay |
| 13 | GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | G5 | yes | 1,058 | 2.28 | 63.2 | 31.6 | 12.6 | 6.3 | G5 sync (R-SY-02); lag-corrected state times (R-SY-14) and the window parameters of the live-state pack (make_confirm_window_s, the team-foul window) |
| 14 | GS-STA-04 Ball-control state, possessions and frontcourt status | G6 | yes | 1,082 | 3.16 | 67.2 | 33.6 | 13.4 | 6.7 | G6: control state and basket attacked; frontcourt status and the backcourt count (R-MD-26, R-SR-18) |
| 15 | GS-STA-05 Whistles, call latency and audio events | G7 | yes | 2,521 | 3.57 | 71.5 | 35.7 | 14.3 | 7.1 | G7: whistle recall, precision and onset (R-RF-01); whistle onsets as anchors of the clock map (the merged row R-MM-03) |
| 16 | GS-VIS-10 Track clips for tracking scores | G8 | yes | 25 | 0.91 | 72.7 | 36.3 | 14.5 | 7.3 | G8: HOTA; the tracking scores that every model version prints (R-VA-04) |
| 17 | GS-VIS-11 Camera shot type, replays and stat graphics | P1 |  | 4,269 | 5.73 | 79.6 | 39.8 | 15.9 | 8.0 | R-VI-03: the main-camera filter every vision gate stands on; replay recall for the state record and the live-state replay guard |
| 18 | GS-TAC-02 Screens (atomic tags) | P3 |  | 500 | 16.39 | 99.8 | 49.9 | 20.0 | 10.0 | R-ST-02: the screen detector on film (the movement grammar's largest open item: ball-screen recall); K04: the gate that lets fine coverages be shown |
| 19 | GS-TAC-08 Scheme state per possession (the possession census) | P4 |  | 675 | 3.62 | 104.2 | 52.1 | 20.8 | 10.4 | the scheme state of every second of five games (R-DF-05, R-DF-12); the lists of post, lob, zone and press possessions that four other sets draw from |
| 20 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | P1 |  | 627 | 4.19 | 109.4 | 54.7 | 21.9 | 10.9 | free-throw and throw-in formations (R-DT-13, R-DT-14); the special-situation layer (R-ST-23) |
| 21 | GS-STA-06 Officials, signals and calls | P2 |  | 688 | 3.64 | 113.8 | 56.9 | 22.8 | 11.4 | officials' roles and rotations (R-DT-12, K24); signal and mechanism rows of P2 |
| 22 | GS-TAC-04 Ball actions (passes, drives, shots, dribble moves) | P2 |  | 882 | 3.87 | 118.5 | 59.2 | 23.7 | 11.8 | R-EV-02, R-EV-06: passes and drives on film, the base of every chance row of P3; the ball-actions family of the movement grammar (baseline 2) |
| 23 | GS-TAC-03 Cuts and movement primitives | P3 |  | 1,793 | 6.56 | 126.3 | 63.2 | 25.3 | 12.6 | R-ST-01: the first check of the cut and relocation detectors on film; the cuts and kinematics families of the movement grammar (baseline 2) |
| 24 | GS-TAC-09 Transition phases, numbers and roles | P2 |  | 312 | 4.19 | 132.2 | 66.1 | 26.4 | 13.2 | R-TR-08, R-TR-09: the transition window and class on film; the transition family of the movement grammar (baseline 2) |
| 25 | GS-TAC-07 Matchups, help, switches and closeouts | P4 |  | 873 | 3.83 | 136.9 | 68.4 | 27.4 | 13.7 | R-DF-01: the matchup model against film, the base of every defensive credit; the defense family of the movement grammar (baseline 2): matchup, closeout, help ladder |
| 26 | GS-TAC-06 Post touches, seals and post defense | P3 |  | 88 | 0.86 | 138.4 | 69.2 | 27.7 | 13.8 | R-ST-40: post touch and seal as two labels; R-DF-07b, R-DF-29: post defense, doubles and lob help |
| 27 | GS-TAC-10 Sets, alignments and systems | P3 |  | 269 | 2.76 | 142.2 | 71.1 | 28.4 | 14.2 | R-ST-05: the set matcher against film; the composition family of the movement grammar (baseline 2) |
| 28 | GS-TAC-11 How a chance starts (advance, first pass, first action, matchups) | P3 |  | 184 | 2.70 | 146.0 | 73.0 | 29.2 | 14.6 | the twelve possession-start rows of P3, which name no sample of their own; R-MX-02: why a mismatch arose, the input of the mismatch value rows |
| 29 | GS-TAC-05 Footwork, contests, rebounds and hustle | P2 |  | 532 | 3.09 | 149.8 | 74.9 | 30.0 | 15.0 | R-EV-19: the contest fields the shot-quality model reads; R-DT-21, R-DT-22: footwork from pose, the first check on film |
| 30 | GS-TAC-12 Named-spot checks on film | baseline 1 |  | 293 | 1.07 | 151.4 | 75.7 | 30.3 | 15.1 | R-PC-23: the spot shooting map may be built from play-by-play coordinates; baseline 1 (named spots): the two section-12 items that film labels can settle |
| 31 | GS-VIS-06 Appearance card items | P1 |  | 149 | 0.21 | 151.9 | 75.9 | 30.4 | 15.2 | R-ID-16, in the part that survived the owner's decision |
| 32 | GS-TAC-13 Rated decisions and doubled timing marks | P5 |  | 434 | 2.72 | 155.4 | 77.7 | 31.1 | 15.5 | R-CO-01, R-CO-02: latency rows that can be gated at all; R-VL-05: the first check of the decision-quality sign |
| 33 | GS-TAC-14 Coach reactions, conduct gestures, bench counts | P5 |  | 265 | 0.98 | 156.7 | 78.4 | 31.3 | 15.7 | R-CC-04, R-CC-11: the coach and conduct rows of P5; nothing a gate or a baseline waits for: this set is last |

## 2. The games

The recordings gold-v1 may draw from, as counts. Game keys, dates and the code -> game mapping stay in the private folder.

**Roles.**

| Role | Games | Codes | What it is for |
|---|---|---|---|
| core | 3 | G01, G02, G03 | every possession labelled for events, control state and whistles; every vision set draws from them |
| hold | 1 | G04 | the unseen game: another arena and another source (R-GT-01). Labelled last; its labels are sealed; the system reads it once per release candidate |
| extra | 3 | G05, G06, G07 | games that take part in the sets that need more than three games. Six games (G01-G03, G05-G07): identity, shot type, substitutions, bench. Five games (G01-G03, G05, G06): twelve of the fourteen tactics sets. G05 is the game that carries the owner's 50 screen tags; G06 is a 2026-27 home game, so that three of the five tactics games are home games (R-DQ-17) |
| light | 9 | G08, G09, G10, G11, G12, G13, G14, G15, G16 | games that serve the clock set only: their 1 fps clock maps are the pre-labels. The clock set takes one instant per clock run, about 200 per game, so it needs twelve games (GS-STA-01) |
| source_tier | 1 | G17 | the tournament replay that is not the hold game: the 1080p source of R-GT-03. It carries the frame-exact timing labels beside the core games (make frames, score lag, whistles), the substitution windows and the 1080p jersey windows (OQ-GL-4). Its code is the last one so that the earlier codes keep their meaning |
| development | 0 | - | games for tuning thresholds. Drawn from outside every code above when a tuning task is opened; never called gold (split_rules.tuning) |

Interim: Gold v0 turnovers sit on 11 games of their own (10 of 2025-26 and the exhibition). They keep their registration (R-VA-17) and are not core games unless the draw picks them.

**The draw, by code** (`results/gold_test/sampler.json`; the code to game mapping is private).

| Code | Role | Clock map | Clock availability |
|---|---|---|---|
| G01 | core | yes | 0.70 or more |
| G02 | core | yes | 0.70 or more |
| G03 | core | yes | 0.70 or more |
| G04 | hold | no | not measured |
| G05 | extra | yes | 0.70 or more |
| G06 | extra | yes | 0.70 or more |
| G07 | extra | yes | 0.70 or more |
| G08 | light | yes | below 0.70 |
| G09 | light | yes | below 0.70 |
| G10 | light | yes | 0.70 or more |
| G11 | light | yes | 0.70 or more |
| G12 | light | yes | 0.70 or more |
| G13 | light | yes | 0.70 or more |
| G14 | light | yes | 0.70 or more |
| G15 | light | yes | 0.70 or more |
| G16 | light | yes | 0.70 or more |
| G17 | source_tier | no | not measured |

**Why these games: the selection rule.** The rule the sampler applies. Same pool file and same seed give the same games. The `seed` is 20261202 (seed of every draw of this pack).

1. Frame: recordings with a play-by-play possession cut and a passed intake report. The exhibition is out (no possessions cut).
2. Core (3): one home, one away and one neutral game from the B1G+ 2025-26 group; three different venues; three different scorebug layouts (Fox, FS1 and FS2 count as one layout family; BTN, NBC and Peacock, CBS, ESPN and the conference stream as one each - assumed until the kit labels are made, when the layout is keyed too); three different jersey pairings; one game from each third of the season by game order. No core game has a clock availability below 0.70. The game that carries the owner's screen tags is set aside for G05 before this draw. Among the triples that meet all of this, the seeded draw picks one. If no triple meets all of it, the conditions are dropped in this order until one does: season third, network, jersey pairing.
3. Hold (1): one of the two tournament replays, by the seeded draw: another arena, another source, another scorebug (R-GT-01). The other replay becomes the source-tier game of R-GT-03 and takes the timing labels the rows ask for on "game 1" (OQ-GL-4).
4. Extra (3), in this order: G05 is the game that already carries the owner's screen tags (its 50 tags are kept); G06 is a 2026-27 game by the seeded draw among those with a possession cut (both are home games, which gives the three home games R-DQ-17 asks among the five tactics games); G07 is drawn from the rest of the 2025-26 group, preferring a venue and a layout not yet used.
5. Light (9): from the games with clock maps: two of the four low-availability games, then seven by the seeded draw, each time from the layout family with the fewest games so far, so that every layout of the pool is among the twelve clock games.
6. Source tier (1): the tournament replay that the hold draw did not pick (G17).
7. The list (codes, private keys, strata, seed, hash) is registered before labelling starts (R-VA-16). A game that fails intake later is replaced by the next game of the same draw, and the replacement is logged.

**What the draw gave.** The draw of 2 Dec 2026 on the private pool (tools/specgen/gold/sampler.py --build). The list with game keys is private; these are its checks.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `core_triples_meeting_the_rule` | 39 | triples | triples of the frame that meet every condition that can be checked; no condition had to be dropped | measured: results/gold_test/sampler.json games.checks |
| `layouts_in_clock_games` | 6 | layout families | all six layout families of the pool are among the twelve clock games | measured: results/gold_test/sampler.json games.checks |
| `home_games_among_five` | 3 | games | home games among G01-G03, G05, G06 (R-DQ-17 asks three) | measured: results/gold_test/sampler.json games.checks |
| `d19_share_2025_26` | 0.212 | share | seven of the 33 games with footage of 2025-26 are registered (three core, hold, source tier, G05, G07); D19 asks at least 0.20 | measured: results/gold_test/sampler.json games.checks.d19_register |

**The pool.**

| Group | Recordings | Resolution | Frames per second | Sites | Note |
|---|---|---|---|---|---|
| b1g plus 2025 26 | 31 | 1280x720 | 30.0 | home 16, away 10, neutral 5 | replays with breaks shortened |
| b1g plus 2026 27 | 2 | 1280x720 | 30.0 | home 2 | not yet in registry/games.csv |
| exhibition 2026 27 | 1 | 1280x720 | 30.0 | home 1 | no play-by-play possessions cut |
| tournament replays 2025 26 | 2 | 1920x1080 | 29.97 | neutral 2 | another source and another scorebug; the "game 1" and "game 2" of R-MB-04, R-VA-10 and R-SY-02 |

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `recordings` | 36 | recordings | everything recorded so far | measured: private research pool file, header reads of all 36 files (2 Dec 2026) |
| `games_with_clock_maps` | 33 | games | 1 fps clock readings exist as pre-labels | measured: results/live_state_test/measured_sensors.json |
| `clock_availability_median` | 0.82 | share | share of in-period seconds with a kept clock reading | measured: results/live_state_test/measured_sensors.json (range 0.42-0.92) |
| `low_availability_games` | 4 | games | games below 0.70: the unusual layouts and long hidden stretches | measured: results/live_state_test/measured_sensors.json per_game (0.42, 0.58, 0.66, 0.67) |
| `hidden_runs_per_game` | 73 | runs | median number of stretches with the bug hidden | measured: results/live_state_test/measured_sensors.json clock.hidden_runs (length p50 6 s, p90 19 s, p99 110 s) |
| `recording_standard_met` | 0 | recordings | recordings at 1080p and 59.94 fps, the standard the identity pack sets for player-level numbers (ACC-R1) | measured: header reads - 34 files at 720p 30 fps, 2 at 1080p 29.97 fps (OQ-GL-1) |
| `games_with_possession_cut` | 33 | games | games whose play-by-play possessions are cut and placed on the video | measured: results/gold_test/sampler.json pool (sampler run of 2 Dec 2026) |
| `replays_without_state` | 2 | recordings | the two tournament replays have no clock map and no possession cut: the per-game pipeline has not run on them. The hold game and the source-tier game cannot carry video times until it has | measured: results/gold_test/sampler.json waits_for_pipeline_state |

Not recorded anywhere: Jersey pairing (kit colours of both teams) is stored nowhere. It is labelled once per game (about 1 minute, the kit labels of GS-VIS-03). Until then the draw treats the pairing as unknown: the list is drawn, the kit labels are made, and a triple with two equal pairings is replaced by the next triple of the same seeded order before the list is registered.

**Split rules.**

- **Never trained on.** No gold item is in any training or tuning manifest (R-HR-07). The test is an empty intersection of ids (ACC-GL-9).
- **Decision D19 (held-out register).** Decision D19 asks for a held-out game register of at least 20 % of the games with footage, by game, before any fit (R-VA-11; file registry/holdout_games.csv, which does not exist yet). Rule of this pack: every core, hold, source-tier and extra game is entered in that register before labelling starts. The register is per season: seven of these games are from 2025-26, which is 21 % of its 33 games with footage, and one is from 2026-27 (one of three). If the draw leaves a season under 20 %, one more game of that season is registered as held out and left unlabelled (the sampler adds it). The home / away and opponent-tier balance of the register is checked when the draw is made. Light games are not registered: only their clock instants are gold, and those are protected item by item.
- **Seasons.** Games of 2025-26 may enter gold-v1. D19 does not bar them; "2025-26 held out until the end" is a rule for prediction models (R-PR-04). Without 2025-26 only three recordings remain, all home, and the three arenas of the gold-v1 definition could not be met.
- **Tuning.** Several rows and pack journals plan to fit a value "on gold" (gate targets calibrated on the first three labelled games; screens, composition, transition and defense journals). That is tuning, and gold may not be tuned on. Those labels come from development games, drawn outside the register, labelled by the same guide, and are reported apart.
- **Hold game.** The hold game is never used to choose a threshold, a model or a label rule. Every run on it is logged (run_records.holdout_touched).
- **Single items from other games.** Three parts take one label per game from pool games outside the coded ones: the basket attacked per half on 30 games (GS-STA-04), the opening tip of 35 games (GS-STA-07) and the kit colours of all 36 recordings (GS-VIS-03). Such a game gets no role and no code. Each item is protected like the clock instants of the light games: its id is in the gold manifest and no training or tuning manifest may hold it.
- **The review queue.** The disagreement-ranked queue (R-HR-03, R-MM-05) feeds development and training labels. An item it picks enters gold only in a set marked hard_cases, which is reported apart and never as a gate number. The 10 % random share of the queue is drawn by the sampler with a stored probability and may enter gold.

**Waits for the pipeline.** G17 has no clock and no possessions; G04 has no clock and no possessions.

## 3. Principles

| Id | Principle | Rule | Where it is exact | Acceptance |
|---|---|---|---|---|
| P1 | Every test has its labels | Every requirement or acceptance row whose test needs hand labels is served by one label set, which names the statistic it computes for that row. A set that no row reads is cut. A row that film labels cannot serve is listed under out_of_scope with the reason. | traceability: 237 label-needing rows of the research inventory -> 33 sets, 9 merged rows carried by their parent, 7 rows out of scope. 0 rows without a place, 0 sets without a row. budget.passes: every work item of every set lies in exactly one pass. | ACC-GL-2, ACC-GL-7 |
| P2 | Sample sizes come from statistics | Every n is the result of a power.py call stored beside it: the target, the decision rule, the interval method, the cluster unit, the intra-cluster correlation with its source, the design effect and the effective n. A round number in a requirement is examined (what it can and cannot show) before it is kept or replaced. | statistics.decision_rules and statistics.params; a set states n.parts[].basis and the lint reproduces every one within 1 label. | ACC-GL-3 |
| P3 | Sampling covers the hard cases and stays a probability sample | Strata come from the requirements (orientation slices, jersey pairings, arenas, layouts, shot types, clock situations, crossings, substitution windows, last minute, transition, zones) and from measured data (scorebug availability, hidden stretches). Manifests are seeded and reproducible. Every item stores its inclusion probability, so an oversampled stratum is weighted back. Items picked by model disagreement never enter a gate number. | game_pool.selection_rule, each set's strata and sampling; tools/specgen/gold/sampler.py writes the manifests (private) and results/gold_test/sampler.json: targets against filled per stratum and the hashes. | ACC-GL-4 |
| P4 | The owner's time is budgeted in seconds | Each set states the seconds per item, measured from his own sessions where they exist and estimated with a basis elsewhere, the pre-labelling that is allowed and the pre-labelling that is not, and its hours. Two schedules are given. The order puts first the labels that open the most gates per hour. | hours = sum over the work items of items x seconds / 3600; budget.passes, budget.schedules (minimum and full, at 2, 5 and 10 h a week), budget.cut_list; set_index order. | ACC-GL-10 |
| P5 | Label quality is measured, not assumed | Blind re-show, agreement statistics per label type, adjudication and consistency checks are part of the plan and of the budget. A gold set with e % wrong labels cannot certify a target above 100 - e %. | quality_control: re-show max(5 %, 60 items) per label type, agreement thresholds, 12 consistency checks, the fate of a failed label. | ACC-GL-6, ACC-GL-8 |
| P6 | Frozen means versioned | Gold-v1 is frozen once labelled and checked. A fix makes gold-v1.1 with a changelog. Nothing in gold is ever trained on or tuned on. The hold game stays unseen by the system. Gold v0 enters v1 only after the owner has confirmed every item. | versioning: states, manifest hash, changelog fields, the never-trained-on test, the gold v0 path. | ACC-GL-9 |
| P7 | Better truth replaces hand labels where it exists | An official record replaces hand labels for the quantity it is the record of (score, fouls charged, who is credited). Any other source replaces labels only after its error, measured against hand labels, is below one third of the error the test allows; until then it checks labels. | truth_sources: one row per source with replaces / checks / never. | ACC-GL-2 |

## 4. Statistics in plain words

A test on labels gives a share, for example 96 % of boxes found. The true share of the system is not known; the labels only bound it. Four ideas carry every number of this plan.

- **Lower bound.** From the labels we compute the share the system reaches at least, with 95 % confidence. More labels pull this bound closer to the observed share.
- **Tolerance.** A gate passes when the lower bound is at or above the target minus a stated tolerance. Without a tolerance a system that is exactly as good as the target would fail almost every time, because a bound always sits below the observed share.
- **Clusters.** Labels that share a cause of error are not independent: ten players in one frame, two screens of one possession, every frame of one clip. Such labels count for less than their number. The design effect says by how much, and labels divided by the design effect is the effective n. Every sample size here is an effective n first and a label count second.
- **Zero is a bound too.** "0 swaps" means little without the exposure it was seen on. Zero events in an exposure of E bound the rate at 3.0 / E.

**Two levels of statement.**

- **within gold.** The gate decision. The gold games are a fixed benchmark ("G1 to G8 each pass on gold-v1"). Games are strata, not clusters. Clusters are the units inside a game that share errors: clip, possession, clock run, track. The bound is a statement about the main-camera live play of the gold games. Used for: every pass or fail in this pack.
- **across games.** The statement about games nobody labelled. Games are the clusters; the interval comes from resampling whole games (R-VA-06). With k games the effective n cannot exceed k / icc_game however many labels each game gets. Used for: reported beside every gate number, never a gate in gold-v1: three core games give at most 60 effective labels at icc_game 0.05. The unseen hold game is the check that a pass carries over..

**Decision rules.** Every test of every set names one of these.

| Rule | How a pass is read |
|---|---|
| `share_gate` | A share target p0 (recall, precision, accuracy, share within a tolerance) passes when the one-sided 95 % Wilson lower bound of the effective counts is at or above p0 - tolerance. The point estimate is reported beside it. |
| `zero_gate` | A "100 %" or "0 of them" row passes only with 0 failures. It is reported as 0 of n with the exact bound 1 - 0.05^(1/n_eff); n is chosen so that the bound is the share the row can live with. |
| `zero_event_rate` | A "0 events" row (identity swaps) passes only with 0 events. It is reported with its exposure and the upper bound 3.0 / exposure (exact Poisson, one-sided 95 %). |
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
| `icc_game` | 0.05 | correlation | two labels of one game but different clips. Used only for the across-games statement | measured: results/live_state_test/measured_sensors.json - clock visible per second between 33 games 0.059; private gold v0 - live share among turnovers between 11 games 0.03, "not a clean turnover" 0.21. These are sensor and item properties, not model errors (none exist yet) |
| `min_gap_same_track_s` | 5 | s | two sampled frames of one player are at least this far apart, so that the frame sample is not a set of near copies | assumed: a possession lasts about 18 s and a player changes pose and place within 5 s; checked when icc_same_clip is measured |
| `label_error_share_of_allowed` | 0.333 | share | the label error of a set must stay below this share of the error its strictest gate allows (0.17 % for a 99.5 % gate), or the gate certifies the labels and not the system | published: Northcutt et al. 2021 - at least 3.3 % label errors on average in ten public test sets, enough to flip model rankings (research C.7). One third is assumed |
| `min_games_across` | 7 | games | below this many games the across-games interval is reported as "not informative" instead of as a number | calc: power.max_effective_n(7, 0.05) = 140, the first ceiling above the 135 effective labels the largest class-tier plan needs (plan(0.75, 0.10)); 3 games give 60, 5 give 100 |
| `bootstrap_resamples` | 2,000 | count | resamples of every cluster bootstrap | assumed: enough for a stable 95 % percentile interval; raised if two seeds disagree in the second decimal |

**One worked example of clustering** (computed by `tools/specgen/gold/power.py` when this page is made).

Decision K04 asks at least 75 % fine-coverage accuracy on 300 screens from 5 games. What can 300 screens show?

1. **If the 300 were independent.** The effective n is 300 and the test supports a tolerance of 0.065: a classifier whose true accuracy is exactly 75 % passes in 80 % of runs when "pass" means the lower bound is at or above 0.685.
2. **Screens of one possession are not independent.** He tags about 2.1 screens per possession. Two screens of one possession share the defence and the camera view, so their errors come together (`icc_same_possession` = 0.2, assumed). Design effect = 1 + (2 - 1) x 0.2 = 1.2. Effective n = 300 / 1.2 = 250. Tolerance supported: 0.071. This is the statement inside the five gold games, and it is the gate.
3. **Across games.** For games nobody labelled, the game is the cluster: 60 screens per game, `icc_game` = 0.05 (measured on sensor properties). Design effect = 1 + (60 - 1) x 0.05 = 3.95. Effective n = 75.9. Tolerance supported: 0.136. However many screens each game gets, five games cannot give more than 5 / 0.05 = 100 effective labels.
4. **The bare point rule.** "At least 75 % observed on 300" passes a classifier at exactly 75 % in 53 % of runs: a coin flip. So the gate is read on the lower bound (open question OQ-GL-5).

The same sum for the identity sample of the gold-v1 definition: 2,000 player-frames on 3 games are 667 per game; across games the design effect is 34.3 and the effective n is 58.3. That is why every gate of this plan is read inside the gold games, and the statement across games is printed beside it and checked on the unseen hold game.

**The round numbers of the requirements, examined.** What the round numbers of the requirements can show, each by a power.shows call. The sets repeat the ones they own under n.named_n and the lint re-runs them.

| Where | Named | What it can show | Verdict |
|---|---|---|---|
| gold-v1 definition, identity | 2,000 player-frames on 3 games | across games: effective n 58, half-width 6 points; a zero would bound the wrong share at 5 %. It cannot see a swap at all: a swap of 2 frames is hit by a sparse sample with probability 0.2 % | kept as the balanced slice sample (266 per slice gives coverage to 6 points); the zero-swap claim needs the dense sample (GS-VIS-04) |
| gold-v1 definition, floor points | 200 frames | a p90 known to 4 points; supports a tolerance of 0.063 on a 0.90 share | enough for the p90 row if the 200 frames come from 200 different clips; too few per arena (67) to say anything per arena |
| K04, R-DF-16 | 300 screens from 5 games | inside the five games: effective n 250, tolerance 0.071. Across games: effective n 76, tolerance 0.136. "At least 75 % on 300" as a point rule passes a classifier whose true accuracy is exactly 75 % in 53 % of runs, and one at 72 % in 14 % | kept (owner decision), read as lower bound >= 0.65; per fine class it shows nothing (23 screens per class on average) |
| R-ST-10 and five grammar files | 50 instances per class | half-width 11 points; tolerance 0.152 | can show a failure, not a pass. A class is scored on its own from 125 instances; below that it is reported with its interval |
| K16, R-SY-02, R-VA-10 and the 100-label rows | 100 labels | half-width 6 points on a 0.90 share, tolerance 0.084; a 98 % target needs 149 labels with zero misses | enough for a median or a 0.90 share with tolerance 0.10; not for any target at or above 0.97 |
| R-HR-06 | 5 % blind re-show | 59 re-shows with 0 disagreements are needed for a 95 % bound; 5 % of 200 items is 10 | replaced by max(5 %, 60 items) per label type (quality_control.reshow) |
| R-HR-14 | kappa on 50 shared possessions | a 95 % interval of +-0.20 at 85 % raw agreement: it cannot tell 0.60 from 0.80 | at least 100 shared items per label type (+-0.14) |

## 5. Every test has its labels

The research inventory holds 289 entries: 237 label test, 25 process, 13 audit, 10 gate row no hand label, 4 qa. 221 rows are served by the 33 sets below, 9 merged rows are carried by their parent and 7 are out of scope. No row is without a place and no set is without a row (acceptance ACC-GL-2). The inventory itself is private; its hash is `a930b5c55311`.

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

**Every served row: test, set, statistic, n** (250 lines for 221 rows). The statistic is the name of the test in the set record; the full text of what it computes is there. n is the size of the part the test reads.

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
| R-CC-11 | GS-TAC-14 | technical fouls linked | `zero_gate` | exact | player technicals | 3 | 6 |
| R-CG-03 | GS-VIS-09 | mapping error | `percentile_gate` | wilson | landmark points | 1,764 | 294 |
| R-CG-04 | GS-VIS-09 | foot-point error | `percentile_gate` | wilson | foot points | 2,940 | 294 |
| R-CG-06 | GS-STA-04 | basket attacked | `zero_gate` | exact | basket attacked | 59 | 59 |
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
| R-DT-01 | GS-VIS-01 | recall of on-court players | `share_gate` | wilson | designated team boxes | 3,672 | 735 |
| R-DT-01 | GS-VIS-01 | precision of player detections | `share_gate` | wilson | designated team boxes | 3,672 | 735 |
| R-DT-02 | GS-VIS-01 | on-court players kept by the filter | `share_gate` | wilson | designated team boxes | 3,672 | 735 |
| R-DT-02 | GS-VIS-01 | non-players excluded | `share_gate` | wilson | other team ground points | 2,205 | 441 |
| R-DT-03 | GS-VIS-03 | team label, all pairings | `share_gate` | wilson | player team labels | 3,054 | 611 |
| R-DT-03 | GS-VIS-03 | team label per jersey pairing | `share_gate` | wilson | player team labels | 3,054 | 611 |
| R-DT-03 | GS-VIS-03 | referees | `share_gate` | wilson | referee boxes | 472 | 158 |
| R-DT-04 | GS-VIS-10 | HOTA | `mean_score` | cluster bootstrap | track clips | 25 | 25 |
| R-DT-05 | GS-VIS-04 | players on the court | `zero_gate` | exact | dense truth | 144,000 | 6 |
| R-DT-06 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 144,000 | 6 |
| R-DT-10 | GS-VIS-02 | torso facing error | `percentile_gate` | wilson | facing arrows | 560 | 280 |
| R-DT-12 | GS-STA-06 | official roles and positions | `share_gate` | wilson | role frames | 172 | 58 |
| R-DT-12 | GS-STA-06 | rotations and switches | `share_gate` | wilson | rotations | 106 | 106 |
| R-DT-13 | GS-STA-07 | free-throw lane occupants | `share_gate` | wilson | ft formations | 65 | 65 |
| R-DT-14 | GS-STA-07 | throw-ins found, with attributes | `share_gate` | wilson | throw in first pass | 65 | 65 |
| R-DT-14b | GS-STA-07 | five-second throw-in count | `share_gate` | wilson | throw in counts | 86 | 86 |
| R-DT-14c | GS-STA-07 | throw-in formation | `share_gate` | wilson | frontcourt throw ins | 106 | 106 |
| R-DT-15 | GS-STA-07 | jumpers | `share_gate` | exact | opening tips | 35 | 35 |
| R-DT-16 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-17 | GS-VIS-01 | non-players on the floor during dead balls | `zero_gate` | exact | dead ball non players | 270 | - |
| R-DT-18 | GS-VIS-05 | accuracy per font | `reported` | wilson | gate top up windows | 369 | - |
| R-DT-19 | GS-STA-07 | throw-in spot | `share_gate` | wilson | frontcourt throw ins | 106 | 106 |
| R-DT-20 | GS-VIS-09 | stated uncertainty covers the truth | `reported` | wilson | foot points | 2,940 | 294 |
| R-DT-21 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-22 | GS-TAC-05 | footwork events | `share_gate` | wilson | footwork touches | 125 | 125 |
| R-DT-23 | GS-VIS-09 | stated uncertainty covers the truth | `reported` | wilson | foot points | 2,940 | 294 |
| R-DT-24 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 144,000 | 6 |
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
| R-EV-30 | GS-TAC-01 | attribution fields | `share_gate` | wilson | gold v0 | 202 | 1 |
| R-ID-01 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| R-ID-02 | GS-VIS-02 | detection recall per orientation slice | `share_gate` | wilson | slice sample | 2,835 | 1,421 |
| R-ID-02 | GS-VIS-02 | identity per orientation slice | `share_gate` | wilson | slice sample | 2,835 | 1,421 |
| R-ID-04 | GS-VIS-05 | track-level number | `share_gate` | wilson | gate top up windows | 369 | - |
| R-ID-05 | GS-VIS-05 | readable-size curve | `reported` | cluster bootstrap | read rate windows | 386 | 386 |
| R-ID-06 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 144,000 | 6 |
| R-ID-07 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 144,000 | 6 |
| R-ID-08 | GS-VIS-03 | cross-team swaps | `zero_gate` | exact | player team labels | 3,054 | 611 |
| R-ID-13 | GS-VIS-04 | ablations | `paired_gain` | wilson | dense truth | 144,000 | 6 |
| R-ID-15 | GS-VIS-03 | synthetic kit images | `paired_gain` | wilson | player team labels | 3,054 | 611 |
| R-ID-16 | GS-VIS-06 | card items against the labels | `share_gate` | wilson | card items | 149 | 50 |
| R-ID-17 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| R-MB-01 | GS-STA-03 | makes found, by cue | `reported` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | make frame within 2 frames | `share_gate` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | make frame within 1 frame (stretch) | `reported` | wilson | field goal makes | 208 | 4 |
| R-MB-04 | GS-STA-03 | free-throw make frames | `share_gate` | wilson | free throw makes | 65 | 65 |
| R-MD-02 | GS-STA-04 | control state per frame | `share_gate` | wilson | possession intervals | 561 | 113 |
| R-MD-02 | GS-STA-04 | state changes within 0.2 s | `share_gate` | wilson | possession intervals | 561 | 113 |
| R-MD-03 | GS-STA-04 | inbound attributes | `share_gate` | wilson | inbounds | 188 | 188 |
| R-MD-26 | GS-STA-04 | frontcourt status time and clause | `share_gate` | wilson | crossings | 188 | 188 |
| R-MD-27 | GS-TAC-07 | help position, denial, passes away | `share_gate` | wilson | defender instants | 150 | 75 |
| R-MD-27 | GS-TAC-07 | tag on the roller | `share_gate` | wilson | screen tags | 125 | 125 |
| R-MM-02 | GS-VIS-04 | ablations | `paired_gain` | wilson | dense truth | 144,000 | 6 |
| R-MM-06 | GS-STA-07 | free-throw routine | `share_gate` | wilson | ft routines | 86 | 86 |
| R-MX-02 | GS-TAC-11 | mismatches | `reported` | exact | mismatches | 69 | 5 |
| R-MX-04 | GS-TAC-11 | mismatches | `reported` | exact | mismatches | 69 | 5 |
| R-PC-17 | GS-TAC-04 | shooting hand per player | `zero_gate` | exact | shooting hand players | 10 | 1 |
| R-PC-23 | GS-TAC-12 | play-by-play spot against the video spot | `share_gate` | wilson | shot spots | 86 | 86 |
| R-PL-20 | GS-TAC-03 | changes of direction | `share_gate` | wilson | cod cuts | 106 | 106 |
| R-PL-23 | GS-TAC-13 | metres covered | `percentile_gate` | cluster bootstrap | line crossings | 49 | 49 |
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
| R-SR-10 | GS-VIS-11 | replay recall in the state record | `zero_gate` | exact | replay segments | 299 | 299 |
| R-SR-17 | GS-STA-01 | clock-start trigger | `share_gate` | wilson | clock starts | 188 | 188 |
| R-SR-18 | GS-STA-04 | backcourt count | `share_gate` | wilson | crossings | 188 | 188 |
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
| R-SY-16 | GS-STA-08 | starting lineups | `zero_gate` | exact | period start lineups | 14 | 7 |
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
| R-VI-04 | GS-VIS-11 | replay segments found | `zero_gate` | exact | replay segments | 299 | 299 |
| R-VI-06 | GS-VIS-01 | recall inside usable possessions | `share_gate` | wilson | designated team boxes | 3,672 | 735 |
| R-VI-07 | GS-VIS-01 | false players from graphics | `zero_gate` | exact | graphic regions | 149 | 149 |
| R-VI-19 | GS-VIS-11 | camera view of non-main frames | `share_gate` | wilson | other frames | 1,042 | - |
| R-VI-21 | GS-VIS-11 | stat graphics | `share_gate` | wilson | stat graphics | 1,655 | 42 |
| R-VI-22 | GS-VIS-09 | secondary camera centres | `reported` | exact | secondary cameras | 15 | - |
| R-VL-05 | GS-TAC-13 | decision sign | `share_gate` | wilson | rated decisions | 135 | 135 |
| R-VL-15 | GS-TAC-09 | crash or retreat | `share_gate` | wilson | crash retreat | 128 | 64 |
| R-VL-17 | GS-TAC-07 | rim defender | `share_gate` | wilson | rim attempts | 86 | 86 |
| identity_pack:ACC-1 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| identity_pack:ACC-10 | GS-VIS-04 | restored after a cut, a substitution or a frame entry | `percentile_gate` | cluster bootstrap | dense truth | 144,000 | 6 |
| identity_pack:ACC-2 | GS-VIS-04 | live swap events | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| identity_pack:ACC-3 | GS-VIS-04 | tracking and identity scores | `mean_score` | cluster bootstrap | dense truth | 144,000 | 6 |
| identity_pack:ACC-4 | GS-VIS-04 | coverage of locked labels | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:ACC-5 | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| identity_pack:ACC-6 | GS-VIS-04 | re-confirmed after a crossing | `share_gate` | wilson | dense truth | 144,000 | 6 |
| identity_pack:ACC-8 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 144,000 | 6 |
| identity_pack:ACC-9 | GS-VIS-04 | coverage of locked labels | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:ACC-C1 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 144,000 | 6 |
| identity_pack:ACC-P1 | GS-VIS-04 | forced-label reliability, candidate lists and the probable tier | `reported` | wilson | dense truth | 144,000 | 6 |
| identity_pack:ACC-R2 | GS-VIS-09 | pairwise position noise | `percentile_gate` | cluster bootstrap | foot points | 2,940 | 294 |
| identity_pack:OQ-3 | GS-VIS-05 | readable share and the other read-rate inputs | `reported` | wilson | read rate windows | 386 | 386 |
| identity_pack:OQ-7 | GS-VIS-04 | single-crop rank-1 among teammates | `reported` | wilson | slice sample | 1,862 | 931 |
| identity_pack:gold_sample | GS-VIS-04 | zero wrong locked labels | `zero_event_rate` | poisson | dense truth | 144,000 | 6 |
| identity_pack:substitution_timing | GS-STA-08 | substitution lag | `reported` | cluster bootstrap | sub windows | 245 | 7 |
| identity_pack:substitution_timing | GS-STA-08 | play-by-play row errors | `reported` | wilson | sub windows | 245 | 7 |
| live_state:ACC-LS-G1 | GS-STA-01 | clock within 0.1 s where the bug is visible | `share_gate` | wilson | visible instants | 2,416 | 2,416 |
| live_state:ACC-LS-G1 | GS-STA-01 | hidden frames by age and grade | `reported` | wilson | hidden pinned instants | 423 | 423 |
| live_state:ACC-LS-G2 | GS-STA-03 | provisional makes confirmed or flagged | `zero_gate` | exact | field goal makes | 208 | 4 |
| live_state:cv_event_delay | GS-STA-03 | emit delay of a make | `reported` | cluster bootstrap | field goal makes | 208 | 4 |
| live_state:shot_type_decision_time | GS-VIS-11 | replay decision time | `percentile_gate` | wilson | replay segments | 299 | 299 |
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
| R-DT-08 | no film truth | asks hand-measured speed and heading on 20 runs; needs a radar or a timed reference |
| R-CG-11 | no film truth | asks ball, release and jump height in 3D; one camera gives no height truth |
| R-MM-04 | no film truth | asks a shot arc against a hand measurement; no 3D truth on film |
| R-PL-19 | no film truth | asks jump height to 0.10 m; no reference on film |
| R-PL-07 | no film truth | asks release height and entry angle in 3D; research row |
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

Eleven records: the worked record GS-VIS-04 and ten written on 2 Dec 2026 (sets-vision step). Hours are the owner's active time with no pre-fill, because no box, point or class pre-label has been measured yet; each record says what a passed pilot would save. 11 sets, 167,832 labels, 43.94 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-VIS-01 Person boxes and non-player exclusion | box | G1 | 6 | 6,296 | 9.52 | allowed | box 0.95 |
| GS-VIS-02 Orientation slices and torso facing | player-frame | G1 | 7 | 2,835 | 4.36 | allowed | class 0.8 |
| GS-VIS-03 Team labels by jersey pairing | box | G2 | 8 | 3,562 | 1.52 | allowed | class 0.8 |
| GS-VIS-04 Identity player-frames | player-frame | G3 | 9 | 144,000 | 6.62 | allowed | identity 1 |
| GS-VIS-05 Jersey numbers and the readable share | track | G3 | 4 | 755 | 6.29 | allowed | reading 0.995 |
| GS-VIS-06 Appearance card items | item | P1 | 31 | 149 | 0.21 | allowed | class 0.75 |
| GS-VIS-07 Ball on sampled frames | frame | G4 | 10 | 392 | 1.31 | allowed | class 0.8 |
| GS-VIS-08 Ball event times, touches and rim contact | event | G4 | 11 | 588 | 4.18 | allowed | time 0.95 |
| GS-VIS-09 Floor points and court mapping error | point | G8 | 2 | 4,961 | 3.29 | allowed | point 0.1 |
| GS-VIS-10 Track clips for tracking scores | clip | G8 | 16 | 25 | 0.91 | allowed | box 0.95 |
| GS-VIS-11 Camera shot type, replays and stat graphics | interval | P1 | 17 | 4,269 | 5.73 | allowed | class 0.8 |

**Shared passes of this file.**

- **gold frames.** One seeded list of 735 main-camera stills of the three core games (245 per game), uniform over the seconds in which the game clock runs by the clock map, plus 5 % from the set-up of restarts (free throws, throw-ins). A drawn still that turns out to be a replay or a close-up is rejected with one key and the next one of the list takes its place, so no census of camera segments has to exist first. The sets take the list in its seeded order: floor points the first 294, ball frames the first 392, person boxes all 735. A ground point clicked for GS-VIS-09 is not clicked again for GS-VIS-01. A box drawn for GS-VIS-01 is not drawn again for GS-VIS-02 or GS-VIS-03.
- **ball pass.** GS-VIS-07 and GS-VIS-08 are one sitting. Frames inside a labelled pass or shot flight get their ball state from the event times, with no extra key.
- **identity tracks.** GS-VIS-10 cuts its 25 clips out of the hand-verified tracks of GS-VIS-04 on the core games. If GS-VIS-04 is put off (OQ-GL-1), GS-VIS-10 pays for its own tracks; the record gives both figures.

### GS-VIS-01 Person boxes and non-player exclusion

Gate or phase G1; unit box; order 6; minimum schedule: yes; 6,296 labels; 9.52 h.

**One label.** Where the on-court players are on a still, and what must never be taken for one. On each of the 735 gold frames the sampler names one team (home or away, in turn). The owner draws a box around each on-court player of that team, by four extreme clicks, and clicks the ground point of each on-court player of the other team, so that every player of the frame is known. Two small parts add the cases the gate rows name: people who are not players but stand on the floor during a dead ball (mascot, cheer, band, staff, trainer), and broadcast graphics that show a person. One label is one box, one ground point or one graphic rectangle.

**How many and why.** Cluster unit: frame: the five boxed players of one still. Intra-cluster correlation 0.2 (assumed); design effect 1.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| designated team boxes | 3,672 | 735 | `plan(target=0.995, tolerance=0.005, icc=0.2, cluster_size=5)` | 2,040 effective boxes for a bound at 99 %; times 1.8 for five players per frame |
| other team ground points | 2,205 | 441 | `census(count_per_cluster=5, clusters=441)` | ground points of the other team on the 441 frames that are not floor-point frames (there GS-VIS-09 already holds all ten) |
| dead ball non players | 270 | - | `census(count_per_cluster=90, clusters=3)` | assumed 15 stretches per game with 6 people each; the breaks of these replays are shortened, so the count found may be lower and is reported |
| graphic regions | 149 | 149 | `zero_failure_plan(target=0.98)` | one rectangle per graphic that shows a person (lower third, replay wipe, sponsor card) over main-camera play |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; time block: first half early 0.25, first half late 0.25, second half early 0.375, last five minutes 0.125; play phase: half court 0.69, transition window 0.11, shot and rebound window 0.15, restart set up 0.05.
- **Pre-label.** Allowed. By: session: proposes the stills, the candidate dead-ball stretches and the candidate graphics. Boxes are proposed only after the pilot. Never shown: a box from the system under test; a box shown before he has keyed how many players he sees.
- **Seconds.** Mean 5.442 s per label. Work items: boxes of the designated team 3,672 x 7 s (published); ground points of the other team 441 x 6 s (published); count and phase keys 735 x 3 s (assumed); dead-ball boxes 270 x 7 s (published); graphic rectangles 149 x 7 s (published); dead-ball and graphic stills opened 194 x 3 s (assumed); rejected draws 130 x 1.5 s (assumed).
- **Hours.** 9.52 h of active time. hours if pre label opens: 5.8 h (if proposed boxes pass the pilot: 1.6 s to check a box and 7 s to redraw an assumed 30 % of them is 3.7 s per box).
- **Agreement.** box: share of re-shown boxes with intersection over union at or above 0.7 against the first box (at least 0.95); count: share of re-shown frames with the same number of on-court players (at least 0.95).
- **Exists already.** none: no box exists. Reusable: the ground points of GS-VIS-09 on frames 1-294; the play-by-play times for the phase windows.

### GS-VIS-02 Orientation slices and torso facing

Gate or phase G1; unit player-frame; order 7; minimum schedule: yes; 2,835 labels; 4.36 h.

**One label.** One on-court player on one still, with his box and three things about his body: the orientation slice (one of the seven of R-ID-02), where his chest points (an arrow on the floor plane), and his stance. The slice part is a balanced sample, 405 player-frames per slice, because every slice needs its own verdict. Common slices come from the boxes of GS-VIS-01. Rare slices (bent over, airborne, on the floor) are topped up from play-by-play windows where they happen.

**How many and why.** Cluster unit: frame: at most two player-frames of one slice per still. Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| slice sample | 2,835 | 1,421 | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=2, strata=7)` | 337 effective per slice, times 1.2 for two players per still, times 7 slices |
| facing arrows | 560 | 280 | `half_width_plan(p=0.5, half_width=0.1, icc=0.2, cluster_size=2, strata=5)` | the share within 20 degrees known to 10 points in each of five slices |

- **Strata.** orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142; game: G01 0.334, G02 0.333, G03 0.333; source: gold frame 0.649, event window top up 0.351.
- **Pre-label.** Allowed. By: session: proposes the top-up windows from the play-by-play. The slice is proposed only after the pilot. Never shown: a facing angle from the pose model under test.
- **Seconds.** Mean 5.54 s per label. Work items: slice keys on gold frames 2,205 x 2 s (assumed); top-up stills found 331 x 10 s (assumed); top-up boxes 661 x 7 s (published); facing arrows with stance keys 560 x 6 s (assumed).
- **Hours.** 4.36 h of active time. hours if pre label opens: 3.1 h (slice keys become confirms at an assumed 1 s and top-up boxes at 3.7 s).
- **Agreement.** class: Cohen's kappa of the orientation slice between the first key and the blind re-show, with the confusion table (at least 0.8); class: Cohen's kappa of the facing sector (eight sectors of 45 degrees) between the two arrows; the median difference in degrees is printed beside it (at least 0.8).
- **Exists already.** none. Reusable: the boxes of GS-VIS-01; the court mapping of GS-VIS-09 on frames 1-294 turns an image arrow into a floor direction.

### GS-VIS-03 Team labels by jersey pairing

Gate or phase G2; unit box; order 8; minimum schedule: yes; 3,562 labels; 1.52 h.

**One label.** The team of every box. For the players this is no new mark: a box of GS-VIS-01 was drawn for the team the sampler named, so it carries home or away. New here are the referees, boxed on the first 158 gold frames, and one label per recording of the pool: the kit colours of both teams, which is the jersey pairing nobody has written down.

**How many and why.** Cluster unit: frame: the five boxed team-mates of one still. Intra-cluster correlation 0.5 (assumed); design effect 3.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| player team labels | 3,054 | 611 | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=5)` | 1,018 effective labels, times 3.0 for five team-mates per frame |
| referee boxes | 472 | 158 | `plan(target=0.97, tolerance=0.03, icc=0.2, cluster_size=3)` | boxes of the referees in view |
| kit labels | 36 | - | `census(count_per_cluster=36, clusters=1)` | kit colours of both teams, once per recording of the pool |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; team: home 0.5, away 0.5.
- **Pre-label.** Allowed. By: session: the team of a player box is set by the sampler's named team, not guessed. Referee boxes are proposed only after the box pilot of GS-VIS-01. Never shown: a team guessed from colour by a model.
- **Seconds.** Mean 1.534 s per label. Work items: referee boxes 472 x 7 s (published); kit colours per recording 36 x 60 s (assumed).
- **Hours.** 1.52 h of active time.
- **Agreement.** class: Cohen's kappa of the class (home, away, referee) on re-shown boxes (at least 0.8); box: share of re-shown referee boxes at intersection over union 0.7 (at least 0.95).
- **Exists already.** none; the registry has no kit column. Reusable: every player box of GS-VIS-01.

### GS-VIS-04 Identity player-frames

Gate or phase G3; unit player-frame; order 9; minimum schedule: yes; 144,000 labels; 6.62 h.

**One label.** Who each on-court player is, on hand-verified tracks. Two parts with two jobs. The DENSE part is the identity pack's gold sample: stretches of live play in which every player has a hand-verified track, with truth on every frame near cuts, chain boundaries and encounters and at 2 Hz elsewhere. It is the exposure in which a swap can be seen, so it carries the zero. The SLICE part is the 2,000 player-frames of the gold-v1 definition, re-sized: a balanced sample over the seven body orientations, drawn from inside the dense part, which adds one label (the orientation) and carries the coverage figure per slice.

**How many and why.** Cluster unit: frame (slice part: two player-frames per sampled frame); game for the event counts of the dense part. Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| dense truth | 144,000 | 6 | `zero_event_plan(max_rate=0.025, units_per_exposure=1,200, round_exposure_to=20)` | max_rate 0.025 = one event per 40 live minutes (one game); 1,200 grid player-frames per live minute; 20 live minutes per game |
| slice sample | 1,862 | 931 | `half_width_plan(p=0.3, half_width=0.06, icc=0.2, cluster_size=2, strata=7)` | coverage near 0.30 (the identity harness reaches 0.29-0.38 of in-view frames with near-perfect cues), known to 6 points per slice |

- **Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; time block: first half early 0.25, first half late 0.25, second half early 0.25, last five minutes 0.25; orientation slice: facing camera 0.143, back turned 0.143, side left 0.143, side right 0.143, bent over 0.143, airborne 0.143, on the floor 0.142.
- **Pre-label.** Allowed. By: session: boxes and tracks proposed from key frames it has stepped through; the roster pick of a stretch start prefilled from the stretch before and the play-by-play lineup. Never shown: an identity taken from a chain of the system under test; any face cue or headshot; a jersey number guess shown before GS-VIS-05 has measured the read rate.
- **Seconds.** Mean 0.165 s per label. Work items: stretch starts 2,400 x 4 s (assumed); encounter checks 1,440 x 6 s (assumed); orientation slices 1,862 x 3 s (assumed).
- **Hours.** 6.62 h of active time.
- **Agreement.** identity: share of re-shown stretch starts and encounter checks with the same player (at least 1).
- **Exists already.** none: no identity label exists. Reusable: nothing. The play-by-play lineups are a check (CC-03), not labels.

### GS-VIS-05 Jersey numbers and the readable share

Gate or phase G3; unit track; order 4; minimum schedule: yes; 755 labels; 6.29 h.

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

Gate or phase P1; unit item; order 31; minimum schedule: no; 149 labels; 0.21 h.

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

Gate or phase G4; unit frame; order 10; minimum schedule: yes; 392 labels; 1.31 h.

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

Gate or phase G4; unit event; order 11; minimum schedule: yes; 588 labels; 4.18 h.

**One label.** Two kinds of item, each marked by stepping frames. A touch item is one player's touch of the ball: the frame the pass to him leaves the passer, the frame he catches it, how many times he dribbles, with which hand, and the frame the ball leaves him again (pass, shot or turnover). A shot item is one field-goal try: the release frame and, for a miss, what the ball hit. One touch item gives a pass start, a catch, a touch time and a dribble count at once.

**How many and why.** Cluster unit: possession: one touch item per sampled possession; shots are their own draw. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| touches | 294 | 294 | `plan(target=0.9, tolerance=0.05)` | touch items, one per sampled possession |
| shots | 294 | 294 | `plan(target=0.9, tolerance=0.05)` | field-goal tries drawn from the play-by-play shot rows |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; touch start: pass 0.85, rebound steal or throw in 0.15; shot result: make 0.45, miss 0.55.
- **Pre-label.** Allowed. By: session: cuts the clip from the play-by-play row and the clock map (a machine reading); no frame is proposed. Never shown: an event time from the tracker under test.
- **Seconds.** Mean 25.6 s per label. Work items: touch items 294 x 37 s (assumed); next catches 44 x 8 s (assumed); shot items 294 x 13 s (assumed).
- **Hours.** 4.18 h of active time.
- **Agreement.** time: share of re-shown marks within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); count: share of re-shown touches with the same dribble count (at least 0.95); class: Cohen's kappa of the rim contact class (at least 0.8).
- **Exists already.** none. Reusable: the play-by-play shot rows as the shot frame; the possession cut; the clock maps.

### GS-VIS-09 Floor points and court mapping error

Gate or phase G8; unit point; order 2; minimum schedule: yes; 4,961 labels; 3.29 h.

**One label.** Clicked points on a still. First, six painted court landmarks, each with its name: their true place on the court is known from the court file, so they give the mapping error of that frame with no further truth. Second, the ground point of every on-court player: mapped through the six landmarks it is the player's true floor position, to about 0.1 m. The frames are the first 294 gold frames. Three small parts serve single rows: which feet are on the floor, the head coach's ground point, and a hand estimate of where each secondary camera stands.

**How many and why.** Cluster unit: frame: all points of one still share one camera pose. Intra-cluster correlation 0.2 (assumed); design effect 2.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| landmark points | 1,764 | 294 | `plan(target=0.9, tolerance=0.05, icc=1, cluster_size=6)` | six named landmarks on each of 294 frames |
| foot points | 2,940 | 294 | `census(count_per_cluster=10, clusters=294)` | all ten, not a few: it costs 10.5 s a frame, needs no rule for choosing players, and gives the pairs per game that ACC-R2 reads |
| grounded feet | 226 | 57 | `half_width_plan(p=0.9, half_width=0.05, icc=0.2, cluster_size=4)` | left and right foot on the floor or not, for two random players on 57 frames |
| coach points | 156 | 156 | `plan(target=0.5, tolerance=0.1)` | ground point of a head coach in view |
| coach box clips | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | clips of 5 s labelled in or out of the coaching box |
| secondary cameras | 15 | - | `census(count_per_cluster=5, clusters=3)` | assumed five cameras per venue; the count found is reported |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; camera pose: half court left 0.38, half court right 0.38, midcourt pan 0.16, tight zoom 0.08.
- **Pre-label.** Allowed. By: session: none; the tool asks for landmarks by name. Never shown: a landmark or a ground point from the court mapping or the detector under test.
- **Seconds.** Mean 2.388 s per label. Work items: landmark frames 294 x 18 s (assumed); ground points 294 x 10.5 s (published); grounded feet 226 x 1.5 s (assumed); coach points 156 x 3 s (assumed); coach clips 86 x 10 s (measured); secondary cameras 15 x 120 s (assumed).
- **Hours.** 3.29 h of active time. hours gate parts: 2.42 h (landmarks, ground points and grounded feet: what G8 needs. The coach and camera parts serve two Should rows of later phases and can wait).
- **Agreement.** point: median distance in metres on the court between the first click and the re-click of the same landmark or player (at most 0.1 m); class: Cohen's kappa of the foot keys and of the in-or-out label (at least 0.8).
- **Exists already.** none: no floor point exists. Reusable: config/court_ncaa_men.yaml gives every landmark its coordinates.

### GS-VIS-10 Track clips for tracking scores

Gate or phase G8; unit clip; order 16; minimum schedule: yes; 25 labels; 0.91 h.

**One label.** A clip is 30 s of main-camera play in which every on-court player has a hand-verified track: a box on each frame and one id from entry to exit, checked through every encounter. Tracking scores are means over such clips. The 25 clips are cut out of the dense stretches of GS-VIS-04 on the three core games, so the tracks are not made twice. Two things are added here: a check of box tightness, which the identity set does not need and the scores do, and court landmarks once a second on five clips, for the score that also asks where a player stands.

**How many and why.** Cluster unit: clip: one score per clip. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| track clips | 25 | 25 | `mean_plan(sd=0.1, half_width=0.04)` | a mean known to 0.04 if single clips scatter by 0.10 (assumed until the first model run prints the spread) |
| game state clips | 5 | 5 | `mean_plan(sd=0.1, half_width=0.09)` | clips that also carry court landmarks once a second |
| box audit | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | the box agreement the pack asks of gate labels: 0.95 at intersection over union 0.7 |

- **Strata.** game: G01 0.32, G02 0.32, G03 0.36; clip kind: half court set 0.4, transition 0.3, crowded paint 0.3.
- **Pre-label.** Allowed. By: session: the tracks are those of GS-VIS-04 (boxes proposed from key frames, every track verified by him). Never shown: a track or a box from the tracker under test.
- **Seconds.** Mean 130.56 s per label. Work items: box audit 188 x 3 s (assumed); landmark frames of the game-state clips 150 x 18 s (assumed).
- **Hours.** 0.91 h of active time. hours if identity set is put off: 1.43 h (his part of making the 25 clips alone: 250 stretch-start picks at 4 s and 150 encounter checks at 6 s more. The session's part is then about 50 h at the published rate).
- **Agreement.** box: share of audited boxes with intersection over union at or above 0.7 between the stored box and his (at least 0.95); identity: share of re-shown encounter checks with the same two players (at least 1).
- **Exists already.** none. Reusable: the hand-verified tracks of GS-VIS-04 on G01-G03: 60 live minutes, of which the clips take 12.5.

### GS-VIS-11 Camera shot type, replays and stat graphics

Gate or phase P1; unit interval; order 17; minimum schedule: no; 4,269 labels; 5.73 h.

**One label.** Three kinds of label about what the broadcast shows. A frame label: the shot type of one sampled instant (nine classes), and for an instant that is not the main camera, the camera view. A replay segment: its first and last frame, found as a census on six games, because a missed replay is the costly error (a replayed basket must never score twice). A stat graphic: its text, typed out. No census of every camera cut is asked: the other vision sets reject a non-main still at the draw, with one key.

**How many and why.** Cluster unit: camera interval: about 1.5 sampled instants fall into one unbroken main-camera interval. Intra-cluster correlation 0.5 (assumed); design effect 1.25.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| main camera frames | 1,273 | 849 | `plan(target=0.99, tolerance=0.01, icc=0.5, cluster_size=1.5)` | 1,018 effective instants, times 1.25 |
| other frames | 1,042 | - | `census(count_per_cluster=1,042, clusters=1)` | he labels instants down the list until 1,273 are main camera; at an assumed main-camera share of 0.55 that is 2,315 instants. The share is printed after the first 200 |
| replay segments | 299 | 299 | `zero_failure_plan(target=0.99)` | the fewest segments at which zero misses show 99 %; at an assumed 50 per game that is six games |
| stat graphics | 1,655 | 42 | `plan(target=0.95, tolerance=0.05, icc=0.2, cluster_size=40)` | characters of typed stat graphics |

- **Strata.** game: G01 0.167, G02 0.167, G03 0.167, G05 0.167, G06 0.166, G07 0.166; frame class: main wide 0.55, other 0.45.
- **Pre-label.** Allowed. By: session: a candidate list of replay segments. No shot type and no boundary frame is filled in. Never shown: a shot type from the classifier under test.
- **Seconds.** Mean 4.831 s per label. Work items: shot type of sampled instants 2,315 x 4 s (assumed); camera view of non-main instants 1,042 x 2 s (assumed); replay segments 299 x 20 s (assumed); scan of dead-ball time 3 x 540 s (measured); stat graphics 42 x 40 s (assumed).
- **Hours.** 5.73 h of active time. hours replay part: 2.11 h (replay segments and the scan: the part the live-state pack waits for).
- **Agreement.** class: Cohen's kappa of the shot type between the first key and the blind re-show, with the confusion table (at least 0.8); time: share of re-stepped replay starts within 2 frames (at least 0.95); reading: share of re-typed graphic lines that are identical (at least 0.98).
- **Exists already.** none: no shot-type label exists. Reusable: the 1 fps stills and the hidden-scorebug stretches of the live-state measurements, as hints for the candidate list.

## 7. State sets (gates G5 to G7 and the live-state pack)

Eight records: the worked record GS-STA-01 and seven written on 2 Dec 2026 (sets-state step). Hours are the owner's active time. No frame, class or state is pre-filled: he is shown machine readings of the bug and the official play-by-play, nothing the session judged. 8 sets, 10,042 labels, 27.26 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-STA-01 Game clock and scorebug | instant | G5 | 3 | 3,534 | 7.44 | allowed | reading 0.995 |
| GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | event | G5 | 13 | 1,058 | 2.28 | allowed | time 0.95 |
| GS-STA-03 Make frames | event | G5 | 12 | 273 | 0.95 | allowed | time 0.95 |
| GS-STA-04 Ball-control state, possessions and frontcourt status | interval | G6 | 14 | 1,082 | 3.16 | allowed | class 0.8 |
| GS-STA-05 Whistles, call latency and audio events | event | G7 | 15 | 2,521 | 3.57 | not allowed | time 0.95 |
| GS-STA-06 Officials, signals and calls | event | P2 | 21 | 688 | 3.64 | not allowed | class 0.75 |
| GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | event | P1 | 20 | 627 | 4.19 | allowed | identity 1 |
| GS-STA-08 Substitution times and lineups from video | event | G3 | 5 | 259 | 2.03 | allowed | identity 1 |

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

Gate or phase G5; unit instant; order 3; minimum schedule: yes; 3,534 labels; 7.44 h.

**One label.** The clock the scorebug shows, to the frame. R-SR-01 asks the clock state on every frame, right within 0.1 s on 99.5 % of them. One game has about 132,000 frames in period, and above 1:00 the bug shows whole seconds, so truth cannot be a label per frame. Truth is a sample of INSTANTS: one video frame, the reading on it, and the two tick frames (the frames on which the digit changes) that bracket it. Between two ticks the clock is known to one frame. The same items carry the shot clock, the running flag and the period. Three smaller parts add the clock starts with their trigger, the shot-clock resets with their cause, and instants inside hidden stretches whose clock is pinned by the readings on both sides.

**How many and why.** Cluster unit: clock run (the stretch between a start and a stop of the game clock, or between a stop and a start); one instant per run. Intra-cluster correlation 0.5 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| visible instants | 2,416 | 2,416 | `plan(target=0.995, tolerance=0.005, icc=0.5, cluster_size=1, weight_deff=1.184)` | 2,040 effective instants, times 1.184 for the weighting |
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

Gate or phase G5; unit event; order 13; minimum schedule: yes; 1,058 labels; 2.28 h.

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

Gate or phase G5; unit event; order 12; minimum schedule: yes; 273 labels; 0.95 h.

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

Gate or phase G6; unit interval; order 14; minimum schedule: yes; 1,082 labels; 3.16 h.

**One label.** R-MD-02 asks the ball-control state on every frame. Nobody labels 400,000 frames, and inside one possession the frames stand or fall together. Truth is a list of CHANGES: the frame on which the state changes and the new state (one of six: one team's ball, the other team's ball, contested, in flight, inbound pending, dead). Between two changes every frame is known. 113 possessions of the core games are labelled in full this way, about five changes each. Four smaller parts ride on the same clips or on a still: the attributes of an inbound (side, court half, team), the frame a team gains frontcourt status with the clause that gave it, the basket a team attacks in a half, and the closely-guarded count of a hold.

**How many and why.** Cluster unit: possession: about five labelled changes each. Intra-cluster correlation 0.2 (assumed); design effect 1.8.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| possession intervals | 561 | 113 | `plan(target=0.9, tolerance=0.05, icc=0.2, cluster_size=5, weight_deff=1.06)` | 294 effective changes, times 1.8 for five changes per possession, times 1.06 for the weighting |
| crossings | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | possessions that begin in the backcourt: control-start frame, frontcourt frame, clause |
| inbounds | 188 | 188 | `plan(target=0.95, tolerance=0.05)` | inbound-pending intervals with side, court half and team |
| basket attacked | 59 | 59 | `zero_failure_plan(target=0.95)` | the basket the home team attacks, per game and half |
| closely guarded holds | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | holds under a close defender in the frontcourt, with start and end frame |

- **Strata.** possession kind: plain 0.6, scramble 0.4; game: G01 0.334, G02 0.333, G03 0.333; offense: msu 0.5, opponent 0.5; possession length: under 8 s 0.2, from 8 s 0.8; inbound place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2.
- **Pre-label.** Allowed. By: session: the play-by-play gives the order of the states of a possession (rebound, make, foul, turnover) and the clock map places them to a few seconds; the transition type is derived afterwards. Never shown: a control state from the tracker under test; the possession cut as the time of a change.
- **Seconds.** Mean 10.51 s per label. Work items: full possessions 113 x 56 s (published); crossings inside full possessions 80 x 8 s (assumed); other crossings 108 x 14 s (assumed); added inbounds 109 x 8 s (assumed); basket attacked 59 x 5 s (assumed); closely-guarded holds 86 x 20 s (assumed).
- **Hours.** 3.16 h of active time. hours split: gate parts 2.68, other parts 0.48 (other = the closely-guarded holds (R-SR-19, a Should row of P2)).
- **Agreement.** class: Cohen's kappa of the state per frame on the re-shown possessions, with the confusion table of the six states (at least 0.8); time: share of re-shown change, crossing and hold marks within 3 frames (0.1 s, half of what the rows allow) (at least 0.95); count: share of re-shown possessions with the same number of changes (at least 0.95).
- **Exists already.** no hand label. 4,456 possession cuts on 33 games come from the play-by-play. Reusable: the cuts as the sampling frame and as clip windows; the play-by-play order as the proposed order of states.

### GS-STA-05 Whistles, call latency and audio events

Gate or phase G7; unit event; order 15; minimum schedule: yes; 2,521 labels; 3.57 h.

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

Gate or phase P2; unit event; order 21; minimum schedule: no; 688 labels; 3.64 h.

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

Gate or phase P1; unit event; order 20; minimum schedule: no; 627 labels; 4.19 h.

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
| opening tips | 35 | 35 | `census(count_per_cluster=1, clusters=35)` | the two jumpers of the opening tip |
| oob plays | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | balls out of bounds with last toucher, touch frame and cause |
| exit points | 35 | 35 | `mean_plan(sd=0.3, half_width=0.1)` | out-of-bounds plays with the exit point and six landmarks clicked |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; free throw trip: two shots 0.6, one and one 0.2, and one 0.15, three shots or technical 0.05; throw in place: backcourt end line after score 0.5, sideline 0.3, frontcourt baseline 0.2; frontcourt throw in: baseline 0.4, sideline 0.6; timeout kind: team 0.383, media 0.617.
- **Pre-label.** Allowed. By: official record only: the play-by-play gives the list of free throws, timeouts and tips, the after-timeout flag and the ten players on the court as the pick list for every jersey number. Never shown: a set or formation name from the session (type right on 17 of 41 in the screens pilot); lineups as truth for who stands where.
- **Seconds.** Mean 24.05 s per label. Work items: free-throw lane spaces 65 x 40 s (assumed); free-throw routines 86 x 20 s (assumed); first-pass targets 65 x 8 s (assumed); throw-in counts 86 x 18 s (assumed); formations and spots 106 x 12 s (assumed); after-timeout possessions 98 x 45 s (assumed); opening tips 35 x 12 s (assumed); out-of-bounds plays 86 x 22 s (assumed); exit points 35 x 20 s (assumed).
- **Hours.** 4.19 h of active time. hours split: gate parts 0, other parts 4.19 (no gate reads this set; it is not in the minimum schedule. The after-timeout part alone is 1.23 h).
- **Agreement.** identity: share of re-shown items with the same player in every field (lane spaces, first-pass target, last toucher, jumpers) (at least 1); time: share of re-shown routine, count and touch marks within 2 frames (at least 0.9); class: Cohen's kappa of formation, spot, cause and set family (at least 0.75); point: median distance between two clicks of one exit point, in metres on the floor (at most 0.1).
- **Exists already.** none. The screens tool holds a start tag per possession cut (live, transition, baseline or sideline out of bounds), made from the play-by-play. Reusable: those tags as the list of frontcourt throw-ins; the inbounds of GS-STA-04; the clock starts of GS-STA-01; the whistles of GS-STA-05.

### GS-STA-08 Substitution times and lineups from video

Gate or phase G3; unit event; order 5; minimum schedule: yes; 259 labels; 2.03 h.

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

Fourteen records. GS-TAC-02 is the worked example of the core step and is unchanged; the other thirteen were written on 2 Dec 2026. 14 sets, 7,368 labels, 54.05 h.

| Set | One label is | Gate | Order | Labels | Hours | Pre-label | Agreement |
|---|---|---|---|---|---|---|---|
| GS-TAC-01 Turnovers (gold v0 into v1) | item | P2 | 1 | 268 | 1.40 | allowed | class 0.75 |
| GS-TAC-02 Screens (atomic tags) | possession | P3 | 18 | 500 | 16.39 | not allowed | class 0.75 |
| GS-TAC-03 Cuts and movement primitives | event | P3 | 23 | 1,793 | 6.56 | not allowed | class 0.75 |
| GS-TAC-04 Ball actions (passes, drives, shots, dribble moves) | event | P2 | 22 | 882 | 3.87 | allowed | class 0.75 |
| GS-TAC-05 Footwork, contests, rebounds and hustle | event | P2 | 29 | 532 | 3.09 | allowed | class 0.75 |
| GS-TAC-06 Post touches, seals and post defense | event | P3 | 26 | 88 | 0.86 | not allowed | class 0.75 |
| GS-TAC-07 Matchups, help, switches and closeouts | interval | P4 | 25 | 873 | 3.83 | not allowed | class 0.75 |
| GS-TAC-08 Scheme state per possession (the possession census) | possession | P4 | 19 | 675 | 3.62 | allowed | class 0.75 |
| GS-TAC-09 Transition phases, numbers and roles | possession | P2 | 24 | 312 | 4.19 | allowed | class 0.75 |
| GS-TAC-10 Sets, alignments and systems | chance | P3 | 27 | 269 | 2.76 | not allowed | class 0.75 |
| GS-TAC-11 How a chance starts (advance, first pass, first action, matchups) | chance | P3 | 28 | 184 | 2.70 | allowed | class 0.75 |
| GS-TAC-12 Named-spot checks on film | event | baseline 1 | 30 | 293 | 1.08 | not allowed | class 0.75 |
| GS-TAC-13 Rated decisions and doubled timing marks | event | P5 | 32 | 434 | 2.72 | not allowed | time 0.9 |
| GS-TAC-14 Coach reactions, conduct gestures, bench counts | clip | P5 | 33 | 265 | 0.98 | allowed | class 0.75 |

### GS-TAC-01 Turnovers (gold v0 into v1)

Gate or phase P2; unit item; order 1; minimum schedule: no; 268 labels; 1.40 h.

**One label.** One item is one turnover candidate: a play-by-play turnover row, a caption hit, or an event the session found and he accepted. The label says what kind it is (live ball with a steal, live ball without a steal, dead ball, not a turnover), who is charged, who gets the steal, and apart from that who touched the ball first (deflector), who ended with it (recoverer) and who committed an offensive foul. It follows the official statistics rule and the final ruling. Gold v0 holds 202 such items on 11 games. For v1 the 40 items the session resolved alone are confirmed by him, the 25 exhibition items are redone in full, 137 stay as they are, and every turnover of the three core games is added (about 66). That turnovers and steals happened and to whom they are credited is the official record; no label repeats it.

**How many and why.** Cluster unit: the item (one event; the same event twice is one item, his rule 7). Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| gold v0 | 202 | 1 | `census(count_per_cluster=202, clusters=1)` | one fixed list; it is not a sample of turnovers |
| v0 reconfirm | 40 | 1 | `census(count_per_cluster=40, clusters=1)` | items of gold v0 decided by the session alone and never shown to him again, outside the exhibition |
| v0 exhibition redo | 25 | 1 | `census(count_per_cluster=25, clusters=1)` | every item of the exhibition game: no play-by-play, 16 of 25 session-resolved, 9 marked not a turnover |
| core census | 66 | 3 | `census(count_per_cluster=22, clusters=3)` | 730 flagged items on 34 games are 21.5 per game |

- **Strata.** list: gold v0 0.754, core census 0.246; kind in v0: live steal 0.475, dead ball 0.431, not a turnover 0.074, other 0.02; half in v0: first half 0.589, second half 0.401, overtime 0.01.
- **Pre-label.** Allowed. By: the session, for the kind only, and only at its own confidence of 85 or more. The play-by-play gives the type and the two teams' lineups as pick lists. Never shown: not a turnover: the session missed all four, so it never proposes it and never drops an item; charged player, steal credit, deflector, recoverer, offensive foul: no pilot measured them; any kind at confidence below 85.
- **Seconds.** Mean 18.74 s per label. Work items: confirm session-resolved items 40 x 42.7 s (measured); redo the exhibition items 25 x 60 s (assumed); census of the core games 66 x 27.5 s (measured).
- **Hours.** 1.40 h of active time.
- **Agreement.** class: Cohen's kappa of the kind on re-shown items, with raw agreement and the confusion table; owner against the session beside it (at least 0.75); identity: share of re-shown items with the same charged player and the same steal credit (at least 1).
- **Exists already.** 202 items on 11 games: 146 decided by him (101 first pass, 27 accepted proposals, 18 own second-pass labels), 56 by the session's resolution. Kinds: live steal 96, dead ball 87, not a turnover 15, other 4. Reusable: 137 items as they are, as test labels only. 40 after his confirmation. The 25 exhibition items are redone. By the pilot rates about 12 of the 56 session-resolved items are wrong.

### GS-TAC-02 Screens (atomic tags)

Gate or phase P3; unit possession; order 18; minimum schedule: no; 500 labels; 16.39 h.

**One label.** Every screen of a sampled possession as one atomic tag, in the owner's own tool and schema: family, type, screener, user, time, the user's read, the screener's action, the exit, the coverage. A combination (Spain, Ram, screen the screener as a set) is derived from its atomic tags and is never tagged. The sampling unit is the possession and every screen in it is tagged, so a detector hit with no tag is a false positive and a possession marked "none" counts. A second pass adds a few attribute fields on 200 ball screens.

**How many and why.** Cluster unit: possession (every screen in it is tagged; two screens of one possession share the tracking and the defence). Intra-cluster correlation 0.2 (assumed); design effect 1.2.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| ball screens | 300 | 5 | `census(count_per_cluster=60, clusters=5)` | the floor K04 names: 300 screens from 5 games |
| off ball screens | 200 | 5 | `census(count_per_cluster=40, clusters=5)` | off-ball screens of the same possessions; they come with the ball screens at 2 to 3 (20 of his first 50 tags) |
| detection recall | 128 | 64 | `plan(target=0.85, tolerance=0.1, icc=0.2, cluster_size=2)` | tagged ball screens the recall row of R-ST-02 needs |
| attribute pass | 200 | 5 | `census(count_per_cluster=40, clusters=5)` | the 200 the attribute rows name |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; offense team: msu 0.5, opponent 0.5; possession start: live 0.7, trans 0.1, blob 0.1, slob 0.1; defense look: man 0.85, zone or press 0.15.
- **Pre-label.** Not allowed. By: nobody for the tag fields. The session cuts the clips, orders the possessions and proposes the start type from the play-by-play.
- **Seconds.** Mean 118 s per label. Work items: tagging pass 500 x 106 s (measured); attribute pass 200 x 30 s (assumed).
- **Hours.** 16.39 h of active time.
- **Agreement.** class: on re-shown possessions: share of screens found both times (same screener and user within 1.0 s); Cohen's kappa of family, type, action and coverage on the screens found both times; raw agreement and the confusion table beside each (at least 0.75); time: share of re-marked screen frames within 2 frames (attribute pass) (at least 0.9).
- **Exists already.** 50 tags on one game (MSU offense): 18 possessions tagged, 6 marked no screen; 20 off-ball, 18 on-ball, 12 hand-off. Two tags carry type values from before the atomic rule (a Ram and a screen-the-screener combination) and must be re-tagged as their atomic screens. Reusable: 48 tags as they are, as test labels only, if that game is G05; the coverage field of 23 of them holds a route (under, over) and needs the coverage added (OQ-GL-6).

### GS-TAC-03 Cuts and movement primitives

Gate or phase P3; unit event; order 23; minimum schedule: no; 1,793 labels; 6.56 h.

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

Gate or phase P2; unit event; order 22; minimum schedule: no; 882 labels; 3.87 h.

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

Gate or phase P2; unit event; order 29; minimum schedule: no; 532 labels; 3.09 h.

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

Gate or phase P3; unit event; order 26; minimum schedule: no; 88 labels; 0.86 h.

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

Gate or phase P4; unit interval; order 25; minimum schedule: no; 873 labels; 3.83 h.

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

Gate or phase P4; unit possession; order 19; minimum schedule: no; 675 labels; 3.62 h.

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

Gate or phase P2; unit possession; order 24; minimum schedule: no; 312 labels; 4.19 h.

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

Gate or phase P3; unit chance; order 27; minimum schedule: no; 269 labels; 2.76 h.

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

Gate or phase P3; unit chance; order 28; minimum schedule: no; 184 labels; 2.70 h.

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

Gate or phase baseline 1; unit event; order 30; minimum schedule: no; 293 labels; 1.08 h.

**One label.** Three checks of the named-spot dictionary against film. (1) On 86 shots: the court region the shooter stands in at the release and the side, as he sees it. The play-by-play coordinate of the same shot must land in the same region. (2) Twelve of those shots are corner threes, three for each team in each half: their side on film against the sign of the provider's x. (3) On the 86 drives of GS-TAC-04: every lift, drift, shake and fill by another attacker and the low man's rotation, each with the frame it starts, so that the timing windows of the dictionary can be compared with what players do. Capture radii and band edges are fitted to tracked positions, not to labels, and are not in this set.

**How many and why.** Cluster unit: the shot; the drive for the responses. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| shot spots | 86 | 86 | `plan(target=0.9, tolerance=0.1)` | shots with the region and side he sees |
| corner three sides | 12 | 4 | `census(count_per_cluster=3, clusters=4)` | the "about 10" of the named-spots page, made 12 so that each team and half has three |
| drive responses | 207 | 86 | `census(count_per_cluster=2.4, clusters=86)` | assumed: 2.4 per drive; about 35 per word, which fixes a mean time to 0.1 s at a spread of 0.3 s |

- **Strata.** game: G01 0.2, G02 0.2, G03 0.2, G05 0.2, G06 0.2; half: first half 0.5, second half 0.5; team: msu 0.5, opponent 0.5.
- **Pre-label.** Not allowed. By: nobody. The session opens the shot item and hides the play-by-play coordinate; it opens each drive with the pick list of the four other attackers. Never shown: the play-by-play coordinate or its region beside the shot; a relocation word from the session.
- **Seconds.** Mean 13.21 s per label. Work items: shot spots 86 x 5 s (assumed); drives watched for responses 86 x 40 s (assumed).
- **Hours.** 1.08 h of active time.
- **Agreement.** class: Cohen's kappa of the region and of the response word on re-shown items (at least 0.75); time: share of re-marked response frames within 2 frames (at least 0.9).
- **Exists already.** the CBBD sign check on 4 exhibition makes. Reusable: the shot items and the drive items of GS-TAC-04.

### GS-TAC-13 Rated decisions and doubled timing marks

Gate or phase P5; unit event; order 32; minimum schedule: no; 434 labels; 2.72 h.

**One label.** Four parts. (1) Rated decisions: on 135 touches he says whether the player had a clearly better option than the one he took, and which. The test reads only the sign. (2) Catch to action: the catch frame and the frame of the first action on 125 touches, marked a second time, blind, at least a week after the first marks of GS-VIS-08. (3) Reaction onsets: the same second mark for the 125 onset frames of GS-TAC-07, with a key for a defender who moved before the pass left the hand. The timing rows ask 80 to 100 ms, which is two to three frames; one mark is good to one frame, so the rows cannot be read until each time has two marks. (4) Fifty runs of a player between two court lines, with the two crossing frames: a known distance to check metres covered.

**How many and why.** Cluster unit: the touch, the pass, the run: one item each. Intra-cluster correlation 0.2 (assumed); design effect 1.

| Part | Labels | Clusters | Basis (power.py) | Why this size |
|---|---|---|---|---|
| rated decisions | 135 | 135 | `plan(target=0.75, tolerance=0.1)` | touches with his rating of the option taken |
| catch to action | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | touches with the second marks of catch and first action |
| reaction onsets | 125 | 125 | `plan(target=0.8, tolerance=0.1)` | pass reactions with the second mark of the onset |
| pre moved onsets | 25 | 125 | `census(count_per_cluster=0.2, clusters=125)` | assumed: one reaction in five |
| line crossings | 49 | 49 | `mean_plan(sd=0.05, half_width=0.014)` | assumed spread of the relative error 5 %; the mean known to 1.4 %. The row names 50 |

- **Strata.** game: G01 0.334, G02 0.333, G03 0.333; pressure: defender within 2 m 0.5, defender beyond 2 m 0.5; touch end: pass 0.6, shot 0.25, drive or other 0.15.
- **Pre-label.** Not allowed. By: nobody. The first marks are hidden when he makes the second; the tool draws the items. Never shown: the first mark of any frame; the stored decision value or its sign; the stored latency.
- **Seconds.** Mean 22.52 s per label. Work items: rated decisions 135 x 30 s (assumed); catch and first-action marks 125 x 16 s (assumed); onset marks 125 x 20 s (assumed); line crossings 49 x 25 s (assumed).
- **Hours.** 2.72 h of active time.
- **Agreement.** time: share of first and second marks of one frame within 2 frames, per frame type (catch, first action, onset, crossing) (at least 0.9); class: Cohen's kappa of the better-option rating on 60 re-shown touches; owner against the session beside it (at least 0.75).
- **Exists already.** none. Reusable: the first marks of GS-VIS-08 (catch, release) and of GS-TAC-07 (onset); the painted distances of config/named_spots.yaml.

### GS-TAC-14 Coach reactions, conduct gestures, bench counts

Gate or phase P5; unit clip; order 33; minimum schedule: no; 265 labels; 0.98 h.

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
| `session_blind_share` | 1 | share | the session labels every item of a set blind where a guide chapter exists; it costs none of the owner's time and gives the largest agreement sample | definition: bounded by the session cost per item (protocol.pre_label_policy.cost) |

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
| CC-03 | numbers on the roster | every jersey number and every player id is on the roster of that team and game, and on the court by the play-by-play lineup at that time (substitution windows allow both players) | 22 |
| CC-04 | one place per player | no player id on two boxes of one frame; no track that holds two ids | 4 |
| CC-05 | clock monotone | the game clock never rises inside a period and never moves while marked stopped; the shot clock is at most 30 and resets only to 30 or 20 | 2 |
| CC-06 | ticks one second apart | while the clock runs, tick frames are one second apart to +-1 frame at the file's frame rate | 2 |
| CC-07 | legal transitions | every labelled change of state is a transition of config/state_machine.yaml from the state before it | 7 |
| CC-08 | named-spot membership | a point labelled with a spot lies inside that spot of config/named_spots.yaml; a floor point lies on its landmark to quality_control point agreement | 7 |
| CC-09 | event order | release before make, pass start before catch, screen set before its use, start before end; every time lies inside its clip window | 23 |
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
| 2 | session | Pre-labels, only for label types the pre_label_policy allows. A pre-label is stored with source session and never overwrites an owner label. |
| 3 | owner | Confirms or corrects every item in the review tool. An item he skips stays out of gold and is counted per stratum. |
| 4 | session | Runs the consistency checks. A failed item goes back to the head of his queue with the failed check named. |
| 5 | owner | Blind re-show of past items, at least 7 days after the first label; adjudication of every disagreement. |
| 6 | session | Agreement report per label type, exclusion report per stratum, then the freeze (versioning). |

**Fields stored with every label.** `set_id`, `set_version`, `item_id`, `game_code`, `labeller`, `labelled_at`, `tool_version`, `guide_version`, `model_version`, `source`, `confirmed_by`, `confirmed_at`, `status`, `inclusion_probability`, `stratum`, `seconds_spent`. R-HR-05 asks who, when, model version and tool version; R-HR-15 the guide version; R-HR-16 and views:ACC-VW-B1 the labeller and the confirmation. seconds_spent is new: it is what makes the next budget a measurement.

**Pre-labelling: what is allowed and what is not.** A pre-label is shown to the owner only for a label type on which the session was measured, blind, against his own labels at or above prelabel_min_accuracy. Below that the item is shown without a guess, and the session's guess is used afterwards as a completeness check only. Every pre-labelled item still needs his confirmation.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `prelabel_min_accuracy` | 0.9 | share | below this a prefilled guess costs more corrections than it saves and pulls the label toward the guess | assumed: at 21 of 22 (0.95) his turnover passes went faster with proposals; at 6 of 9 they did not. Replaced when seconds_spent is logged with and without pre-labels |
| `prelabel_min_pilot_items` | 30 | items | a blind pilot smaller than this cannot open pre-labelling for a label type | published: McHugh 2012 asks at least 30 comparisons for an agreement figure (research C.4) |

| Label type | Pilot | Result | Verdict |
|---|---|---|---|
| turnover kind | 36 items, 11 Nov 2026 | right on 21 of 22 at confidence 85 or more, 6 of 9 at 70-84, 0 of 5 below 70; all 4 "not a turnover" cases missed | pre-label shown at confidence 85 or more only; every flagged item is still shown, because the misses are exactly the items a pre-label would hide |
| screen tags | 24 possessions with 50 owner tags, 11 Nov 2026; first pilot 7 Nov (recall 0.24-0.47) | 82 % of his screens found, 67 % of the session's tags matched one of his; family 37 of 41, screener and user about 90 %, exact type 17 of 41, screener action 14 of 32, coverage 20 of 41; confidence did not predict type correctness | no pre-fill of any tag field. The session's tags are used after he has tagged a possession, as a "look again" list |
| clock readings (1 fps OCR) | 33 games, live-state pack | reject share 1.7 % pooled; ticks consistent on 99.83 % of read seconds | pre-label allowed; it is a machine reading, not a session judgement |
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

**Recommendation.** Two tools. The local review tool stays for everything he reviews by clip (items, possessions, events, instants, intervals, frame classes), with frame stepping added. CVAT, self-hosted, is added for boxes, tracks and points only. FiftyOne is optional for the session's own checks. Label Studio and Roboflow are not used. Both licences are entered in the licence register before the first label (R-HR-14).

**The guide.** One versioned chapter of docs/data/gold_v1_guide.md per label type, with definitions, edge cases and examples, before a label of that type counts (R-HR-15). Every label row cites the guide version. His turnover review notes of 24 Oct (12 rules: control first, offense and defense per sequence, deflector and recoverer, replays never labelled, final ruling, merged duplicates, 1-2 s after the event, the official steal rule) are the turnover chapter. No notes exist for any other label type. The draft is `docs/data/gold_v1_guide.md`.

## 11. Freeze and versions

States of a set: draft, labelled, checked, frozen.

- Gold-v1.0 is frozen when every set of the minimum schedule is labelled and checked: the manifest lists every item and its hash is recorded (R-VA-01). Sets of the full plan join as gold-v1.N minor versions, each with its own manifest hash.
- A frozen label is never edited. A fix makes gold-v1.1: changelog rows (item, old value, new value, why, who, when), a new manifest hash, and both versions kept.
- Every gate report names the gold version. After a fix, the gate is re-run on both versions and the changed items are listed.
- After each model run, items on which the model disagrees with gold at high confidence go back to the owner as an error audit. Published experience: about half of such items are label errors.

- **Never trained on.** Training and tuning manifests contain no gold item id and no frame of a gold clip (R-HR-07). The test is run before every fit and logged in the run record.
- **The unseen game.** G04 is labelled last, by the same guide. "Unseen" means unseen by the system and by whoever tunes it, not by the labeller. Each gate reads it once per release candidate; a second read needs a new release candidate.
- **Regression.** Each model version re-runs every gold test of its phase and of earlier phases (R-VA-09). The tolerance of that check (a drop of more than 1 point blocks) is read on the same labels as a paired test.

**Gold v0 into gold v1.** The interim turnover set of 24 Oct 2026: 202 items from 11 games, registered and frozen as it is (R-VA-17).

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `items` | 202 | items | size of gold v0 | measured: private gold v0 file |
| `owner_decided` | 146 | items | decided by his first pass, his second pass or a proposal he accepted | measured: private gold v0 file, field decided_by |
| `session_resolved` | 56 | items | decided by the session's resolution (22 at confidence 85-92, 34 at 75-84) and not shown to him again | measured: private gold v0 file, field decided_by |
| `expected_wrong_among_resolved` | 12 | items | about 12 of the 56 are wrong by the pilot rates | calc: 22 x 1/22 + 34 x 3/9 = 12.3 from the pilot of 11 Nov (small samples) |
| `exhibition_items` | 25 | items | items of the exhibition game, 16 of them session-resolved, 9 "not a turnover" | measured: private gold v0 file |

1. The 56 session-resolved items are shown to him and confirmed or corrected (OD-GL-1). About 40 minutes at his hard-item speed of 42.7 s.
2. The exhibition items are redone in full: they have no play-by-play, most were session-resolved, and his notes ask a full second pass for caption-only items.
3. Gold v0 is a sample of flagged items, not of turnovers. It can serve the attribution rows (who is charged, steal credit, the "not a turnover" rule). Recall of turnovers needs every turnover of the core games: GS-TAC-01 adds that census.
4. Gold v0 keeps its name and hash. The confirmed items enter gold-v1 as part of GS-TAC-01 with their v0 item ids.

## 12. Truth better than hand labels

replaces = the test reads the source instead of a hand label. checks = the source is compared with the hand labels and every difference is listed. never = the source may not be used as truth.

| Source | Role | For | Limit | Evidence |
|---|---|---|---|---|
| official box score | replaces | final score, points per player, fouls charged, turnovers and steals as credited, minutes | it is the record of what was credited, not of what happened: R-DQ-17 measures the gap per venue | definition: an official record is the truth of the quantity it records |
| play by play | replaces | which scoring event, foul, substitution and timeout happened and in which order; the ten gate rows of traceability.no_hand_label_rows | checks only for times (clock to the second, and late) and for locations | measured: results/live_state_test/measured_sensors.json - the play-by-play wall clock steps backward on 13 % of rows |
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
| `weekly_budget_h` | 2 | h | default weekly review budget | requirement: R-HR-04 |
| `weekly_budget_mid_h` | 5 | h | a middle rate the schedules are also given for; he chooses | assumed: two or three sessions a week |
| `weekly_budget_high_h` | 10 | h | the highest rate the schedules are given for | assumed: about 1.5 h on every day of the week; above this the 7-day gap of the blind re-show starts to bind |
| `overhead_share` | 0.15 | share | clock time over active time inside a session (pauses, tool friction) | measured: his turnover first pass - 101.8 min on the clock for 195 items at 27.5 s active (89.4 min): 14 % |
| `reshow_share` | 0.05 | share | blind re-show, raised per set where min_items asks for more | requirement: R-HR-06 |
| `owner_s_turnover_item` | 27.5 | s | his active time per turnover item, first pass | measured: label timestamps of 24 Oct 2026, 195 items (gaps over 300 s dropped) |
| `owner_s_turnover_hard_item` | 42.7 | s | his active time per disputed turnover item, second pass | measured: label timestamps, 45 items |
| `owner_s_screen_tag` | 106 | s | his active time per screen tag | measured: tag timestamps, 50 tags on 24 possessions, first session on a new tool: an upper value |
| `owner_min_screen_possession` | 3.3 | min | his active time per possession looked at for screens | measured: the same session |
| `screens_per_possession` | 2.1 | tags | tags per possession looked at | measured: 50 tags on 24 possessions of one game; weak |
| `published_box_s` | 7 | s | one box by four clicks; 35-42 s when drawn and verified | published: Papadopoulos et al. 2017 (research C.5) |
| `published_point_s` | 2.4 | s | one point click; 0.9 s for each further point of the image | published: Bearman et al. 2016 (research C.5) |
| `published_dense_tracks_h_per_30s` | 2 | h | full multi-object tracks by key frames, from scratch | published: Scott et al. 2024, TeamTrack (research C.5): 100 minutes of play would be about 400 h, so dense tracks are never the owner's work |

**Passes.** A pass is one visit to one kind of item: a still, a clip, a possession. Every work item of every set lies in exactly one pass. A work item that no shared pass names is a pass of its own set. The time of a visit is counted once, in the set that opens the item; a set that adds keys to an open item counts only its keys. The lint refuses a work item named in two passes.

| Pass | Name | Visits | What one visit gives | Fills | Hours |
|---|---|---|---|---|---|
| PASS-01 | gold-frame stills | 735 stills | one seeded list of main-camera stills of the three core games; floor points take the first 294, ball frames the first 392, boxes all 735 | GS-VIS-09: landmark frames, ground points, grounded feet; GS-VIS-07: ball stills; GS-VIS-01: boxes of the designated team, ground points of the other team, count and phase keys, rejected draws; GS-VIS-03: referee boxes; GS-VIS-02: slice keys on gold frames, facing arrows with stance keys; GS-STA-06: role stills | 15.59 |
| PASS-02 | made-basket clips | 208 clips | one clip per made field goal of the four timing games: the make frame, the score-change frame of the bug and, on home games, the assist audit | GS-STA-03: field-goal makes; GS-STA-02: score-change frames; GS-TAC-05: assist audit | 1.60 |
| PASS-03 | call items | 125 calls | one look at a foul or violation gives contact frame, signal frame and calling official (whistle set), then mechanism and signal code (officials set) | GS-STA-05: call latency; GS-STA-06: call items from the whistle set, new call items, contact-seen key, primary-area flag | 1.33 |
| PASS-04 | touch items | 294 touches | one touch per sampled possession of the core games: catch and release frames first, then footwork, the defenders' reactions, the rated decision and the second marks | GS-VIS-08: touch items, next catches; GS-TAC-05: footwork touches; GS-TAC-07: pass reactions; GS-TAC-13: rated decisions, catch and first-action marks, onset marks | 7.58 |
| PASS-05 | shot items of the five tactics games | 270 shots | one clip per sampled shot: shot family and hand, contest keys, rim defender, landing and spot | GS-TAC-04: shot items; GS-TAC-05: contest keys; GS-TAC-07: rim defender, landing flag, landing points; GS-TAC-12: shot spots | 1.93 |
| PASS-06 | chain-pass chances | 60 chances | the first 60 chances of the shared possession order: every pass is tagged, and the chance-start record is read from the same viewing | GS-TAC-04: chain-pass chances watched, pass tags; GS-TAC-11: chances shared with the chain pass; GS-TAC-05: deflection marks | 1.91 |
| PASS-07 | drives | 86 drives | the drives found in the drive scan carry the lift, drift, shake and fill timing of the named-spot checks | GS-TAC-04: drive-scan chances watched, drive tags; GS-TAC-12: drives watched for responses | 1.78 |
| PASS-08 | tagged screens | 500 screens | a screen he has tagged is opened again only for keys: switch timing and the matchup tag ride on it | GS-TAC-02: tagging pass, attribute pass; GS-TAC-07: switch timing, screen tags | 16.96 |
| PASS-09 | breaks | 86 breaks | the runs of a labelled break carry the line crossings of the timing set | GS-TAC-09: breaks; GS-TAC-13: line crossings | 3.68 |
| PASS-10 | hand-verified identity tracks | 24 blocks of 5 live minutes | the dense blocks of the identity set; the 25 track clips are cut out of them | GS-VIS-04: stretch starts, encounter checks, orientation slices; GS-VIS-10: box audit | 6.77 |

The ten shared passes hold 59.13 h; 28 passes of single sets hold 66.10 h. Work items in two passes: 0.

**Overlap credit OC-1** (GS-VIS-04, GS-VIS-02), `hours`: 0.78 h. the slice sample of the identity set asks 931 slice confirms on the core games; the pose set has already keyed the slice of about 1,100 player-frames inside the dense blocks of those games. Applies when both sets are labelled. The sampler then takes the keyed player-frames of GS-VIS-02 that lie inside the dense blocks first for the slice sample of GS-VIS-04.

**Schedules.** filled on 2 Dec 2026 from the 33 records (gllib.py --budget; results/gold_test/budget.json). Active hours are the owner's time with the pre-labelling the records allow and no more. Session time is not in these figures.

- **minimum.** the 15 sets that open G1-G8 on the three core games (with the extra games the identity rows ask and the twelve clock games). Rule: every set_index entry with in_minimum true. hours counts every part of those sets; gate_parts_hours counts only the parts a gate reads (hours_split, hours_gate_parts or hours_first_step of the record).
- **full.** every set of the index. Rule: all 33 sets. gate_parts_hours is the figure of the minimum schedule: no set outside it is read by a gate.

## 14. The cut list

Dropped in this order when the hours run out. saves_h is the active time of the named work items (the whole set where scope says so). loses are the rows whose every test reads only the cut parts; a whole-set cut loses every row the set serves. The lint recomputes both. After CUT-12 whole tactics sets are dropped from the end of the order (30, 29, 28 ...); the screens go last among them, because K04 reads them. A set of the minimum schedule is never dropped whole: its n is reduced (reductions), and each reduction is an open question, because it loosens a bound.

The 12 cuts save 15.16 h and cost 31 rows, none of them a gate row.

| Cut | Set | What is dropped | Saves (h) | Rows lost | Why |
|---|---|---|---|---|---|
| CUT-01 | GS-TAC-14 Coach reactions, conduct gestures, bench counts | the whole set | 0.98 | R-CC-04, R-CC-10, R-CC-11 | P5 rows only; no other set rides on its items |
| CUT-02 | GS-VIS-06 Appearance card items | the whole set | 0.21 | R-ID-16 | the row asks protective equipment, which the owner ruled out on 11 Nov (OQ-V4 of sets_vision) |
| CUT-03 | GS-STA-05 Whistles, call latency and audio events | commentary words | 0.97 | R-AU-01 | a Should row; no model uses commentary yet (OQ-S6 of sets_state) |
| CUT-04 | GS-TAC-13 Rated decisions and doubled timing marks | the whole set | 2.72 | R-CO-01, R-CO-02, R-CO-03, R-PL-23, R-VL-05 | second blind marks for timing rows of 80 to 100 ms (P5); the first marks stay in GS-VIS-08 and GS-TAC-07 |
| CUT-05 | GS-STA-07 Restarts, free throws, throw-ins and out-of-bounds plays | after timeout possessions | 1.23 | R-EV-15b | the row is still to calibrate and waits for the set vocabulary of GS-TAC-10 |
| CUT-06 | GS-VIS-09 Floor points and court mapping error | coach points, coach box clips, secondary cameras | 0.87 | R-CC-09, R-VI-22 | two Should rows of later phases; G8 reads none of these parts |
| CUT-07 | GS-TAC-03 Cuts and movement primitives | class hit audit | 2.50 | R-ST-28, movement_grammar:cuts | stage 2 audits detector hits, which cannot exist under the build freeze |
| CUT-08 | GS-STA-06 Officials, signals and calls | the whole set | 3.64 | R-DT-12, R-RF-04, R-RF-05, R-RF-08, R-RF-11, R-RF-12, R-RF-14, R-RF-16, R-RF-17 | needs the officials' manual chapter in the guide first (OQ-S5 of sets_state); no gate reads it |
| CUT-09 | GS-STA-05 Whistles, call latency and audio events | horns, music flags, crowd seconds | 0.70 | R-AU-04, R-AU-05, R-AU-06 | Should rows of P2 inside a minimum set; G7 reads whistles and calls only |
| CUT-10 | GS-STA-04 Ball-control state, possessions and frontcourt status | closely guarded holds | 0.48 | R-SR-19 | a Should row of P2 inside a minimum set; G6 does not read it |
| CUT-11 | GS-STA-02 Timing instants, play-by-play alignment and scorebug lag | shot clock at shot, clock discontinuities | 0.39 | R-PS-11, R-VI-02 | G5 does not read these two parts |
| CUT-12 | GS-VIS-11 Camera shot type, replays and stat graphics | stat graphics | 0.47 | R-VI-21 | typed graphics text; the replay and shot-type parts stay |

**Reductions** (a set of the minimum schedule is never dropped whole; its n is reduced, and each reduction loosens a bound).

| Reduction | Set | What | Saves (h) | What it costs | Question |
|---|---|---|---|---|---|
| RED-01 | GS-STA-01 Game clock and scorebug | 808 visible clock instants instead of 2,416 | 3.57 (calc: (2,416 - 808) x 8 s / 3600; power.plan(0.995, 0.01, weight_deff 1.184) = 808) | the 99.5 % clock row is shown with the bound at 98.5 % instead of 99 % | OQ-GL-11 |
| RED-02 | GS-VIS-01 Person boxes and non-player exclusion | boxes on the first 367 gold frames instead of 735 | 4.5 (calc: sets_vision OQ-V1 - 5.0 h against 9.5 h) | the row "at most 0.5 % lost" of G1 is shown with the bound at 98.5 % instead of 99 % | OQ-V1 of sets_vision |
| RED-03 | GS-VIS-04 Identity player-frames | the dense identity set is put off | 3.03 (calc: 6.62 - (6.29 - 3.22) - (1.43 - 0.91)) | G3 cannot open: the zero-swap row R-ID-01 and the crossing and re-entry rows have no exposure. The session work of the dense set (unmeasured, large) also falls away | OQ-GL-1 |

## 15. Evidence: the plan drawn on the real pool

The sampler (`tools/specgen/gold/sampler.py --build`, seed `20261202`) drew the plan on the private pool: 36 recordings, 33 with a clock map, 33 with a possession cut. 58 parts are reported for the 33 sets: 44 are drawn or are a census (8 of them short), 4 strata wait for P1 detections and 9 ride on other sets. What the pool showed against what the records assumed is in `results/gold_test/README.md`, section 2.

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

**Strata that wait for P1 detections.**

| Set | Part | How it is filled |
|---|---|---|
| GS-VIS-04 | crossings per block | the tracker's crossing detector counts box overlaps of two players per block; the count decides whether the seeded combination stands |
| GS-VIS-04 | orientation slices | the slice of a player-frame is his key on the gold frames (GS-VIS-02); the balanced draw of 266 per slice is made on pose estimates of the dense blocks |
| GS-VIS-04 | encounter and chain boundary windows | the frames within 1 s of cuts, chain boundaries and encounters come from the tracker's own chains; truth stays on the hand-verified tracks |
| GS-VIS-02 | event window top up | rare slices (airborne, on the floor, bent over) are topped up from 1 to 2 s windows around play-by-play shots, rebounds, blocks, fouls and turnovers; which still holds which slice is his key, or a pose estimate once P1 runs. The windows themselves are the events of the core games in this manifest |

Reproducibility: the same pool and seed give the hash `7a6f1f33b9119665`; the synthetic pool gives `cc927a4e6b2a3a46` on any machine (`tests/gold/test_sampler.py`).

## 16. Acceptance of this pack

| Id | Level | Metric | Scope | Threshold | On fail |
|---|---|---|---|---|---|
| ACC-GL-1 | lint | lint | this pack | tools/specgen/gold/gllib.py --check reports 0 problems | spec defect - fix before 0.1.x is accepted |
| ACC-GL-2 | lint | traceability | the 289 entries of the research inventory | every label-needing row is served by a set, carried by a merged parent or listed out of scope with a reason; every set serves at least one such row; every served id exists | add the set, or cut the set nobody reads |
| ACC-GL-3 | lint | sample sizes | every n of every set | the power.py call stored as its basis gives the same labels and clusters within 1; every examined round number re-runs | the n is not a plan: recompute it |
| ACC-GL-4 | sampler | manifests | every set whose strata need no vision (results/gold_test/sampler.json); the strata that need detections are listed as after_p1 with the way they are filled | every stratum is filled to its planned count or listed as short with the count found; the same pool file and seed give the same manifest hash twice; every drawn item has an inclusion probability above 0 | sampler defect, or the stratum does not exist in the pool: say so in the set |
| ACC-GL-5 | lint | hygiene | every file of the pack in the repo | 0 game keys, 0 game dates, 0 clip paths, 0 label rows; games appear as codes G01.. only | remove it; the mapping stays private |
| ACC-GL-6 | labelling | agreement | every label type before its freeze | self-agreement >= 0.95 on max(5 %, 60) blind re-shows; the agreement statistic of the set at or above its threshold; owner against session reported | the label type is paused; the guide is fixed; the items are queued again |
| ACC-GL-7 | lint | every gate has its labels | G1-G8 | every row of a gate list that needs hand labels is served by a set of the minimum schedule | the gate cannot be opened: add the set to the minimum schedule |
| ACC-GL-8 | labelling | label honesty | every gold item | 100 % carry the label_row_fields and the owner's confirmation; 0 gold items whose only labeller is the session | the item is not gold |
| ACC-GL-9 | freeze | frozen and never trained on | every frozen version | manifest hash recorded; the intersection of gold item ids with every training and tuning manifest is empty; the hold game has one logged read per release candidate | the run is void; the leak is removed and logged |
| ACC-GL-10 | lint | hours | every set, every pass, both schedules and the cut list | hours of a set equal the sum of items x seconds / 3600 of its work items to 0.05 h; no work item lies in two passes; a schedule equals the sum of its sets less the overlap credits, and its weeks follow from the formula to 0.1; every cut saves the hours of its work items and loses exactly the rows its parts carry | budget defect |

## 17. Open questions for Aldemir

19 questions of the pack and 25 of the three set files. Each has a recommended answer; "yes to all" is a valid reply. Decisions of 11 Nov 2026 that already bind the plan:

- OD-GL-1: Labels made by Claude count as gold only after the owner confirms them; every label records who made it.
- OD-GL-2: One labelling queue: failed gold first, then disagreement times impact, plus a 10 % random audit.
- OD-GL-3: The identity metric is zero wrong locked labels plus a coverage figure whose target is set after gold-v1.
- OD-GL-4: MSU staff did not respond: no gold sample may depend on staff data (ShotTracker ids, staff vocabulary).
- OD-GL-5: No face data and no headshots anywhere.

### Start here

These nine decide hours or open phase gate P0.9 (guide, tool, game list). Every other question can be answered with "yes to all".

| Question | In short | Recommended |
|---|---|---|
| OQ-GL-1 | Label the dense identity set on the 720p recordings now, or decide after the jersey-number and substitution sets? | After them. The first 386 jersey windows and the first two substitution games cost about 3.8 h and measure the read rate and the substitution lag first. |
| OQ-GL-10 | Weekly labelling rate: 2 h, 5 h or 10 h? | At least 5 h a week until the minimum schedule is done: 14 weeks instead of 35. |
| OQ-GL-11 | Clock set: 2,416 instants or 808? | Time the first 100. Keep 2,416 at 4 s or less each; otherwise 808. |
| OQ-V1 | Person boxes: all 735 frames (9.5 h) or the first 367 (5.0 h)? | The first 367, timed. The rest only if the person filter sits near its limit. |
| OQ-S1 | Control state: 113 sampled possessions (1.8 h) or all 402 (6.3 h)? | The 113. |
| OQ-T3 | Cuts and help actions: one focal player per possession, or all ten? | One focal player. |
| OQ-GL-3 | Game list: 3 core games, 1 hold game, 3 extra games, 9 clock-only games and 1 source-tier replay? | Yes. |
| OQ-GL-18 | The guide draft: which parts do you read before the first label? | The general rules, the anchor table and the first five chapters: about 30 minutes. |
| OQ-GL-19 | Tools: your review tool, plus CVAT on your Mac for boxes, tracks and points? | Yes. |

### Questions of the pack

**OQ-GL-1.** No recording in the pool meets the identity pack's recording standard (1080p, 59.94 fps): 34 are 720p at 30 fps, 2 are 1080p at 29.97 fps. By ACC-R1 none of them may feed player-level numbers. Should the identity gold set be labelled on these recordings anyway?

- Recommended: Label the two cheap measurement sets first (jersey numbers GS-VIS-05, substitutions GS-STA-08) on one 720p game and one 1080p replay. They give the legible-read rate at both resolutions. Decide on the dense identity set (GS-VIS-04) after that; do not spend its hours before.

**OQ-GL-2.** Gate rows give a target but no pass rule. This pack reads "pass" as: the one-sided 95 % lower bound is at or above the target minus a tolerance (min(1 - target, 0.05) for gates, 0.10 for class rows). Without a tolerance a system exactly at its target passes in 5 % of runs. Agree?

- Recommended: Yes. The tolerance is the price of a finite test set; it is printed beside every gate result.

**OQ-GL-3.** Game counts are defined three ways: 3 + 1 (gold-v1), at least 5 (identity pack, K04, R-ST-10, R-DF-01, five grammar files), and "game 1 / game 2" (three timing rows). This pack keeps 3 core games and 1 hold game, adds 3 extra games for the sets that need 5 or 6, and 9 light games for the clock only. Agree?

- Recommended: Yes. Extra games get only the labels of the sets that need them.

**OQ-GL-4.** R-MB-04, R-VA-10 and R-SY-02 ask timing labels on "game 1" and "game 2" (the two tournament replays). One of the two must be the unseen hold game (it is the only other source, R-GT-01), and a hold game cannot also carry development timing labels.

- Recommended: One replay is the hold game. The timing labels move to the three core games plus the other replay.

**OQ-GL-5.** K04 asks at least 75 % on 300 screens from 5 games before fine coverages are shown. As a point rule a classifier at exactly 75 % passes in 53 % of runs. Read it as: lower bound at or above 0.65 on the 300?

- Recommended: Yes; and fine classes are reported one by one with their intervals, never gated one by one (23 screens per class on average).

**OQ-GL-6.** The coverage field of the screens tool has 8 values. Two of them (under, over) describe the on-ball defender's route, not the coverage; they are 23 of the 44 coverage values tagged so far. K04 has 4 coarse classes. May the tool split the field into coverage (drop, hedge, switch, blitz, ice, none) and route (over, under)?

- Recommended: Yes, with the map of enums.maps.coverage_tool_to_coarse. The 23 tags then need the coverage value added (about 10 minutes).

**OQ-GL-7.** There is no second human labeller. R-HR-10 (kappa at or above 0.75), R-HR-14 (kappa on shared possessions) and the defense grammar ("two coaches, kappa at or above 0.6") assume one.

- Recommended: Measure two things and name them honestly: your agreement with yourself on blind re-shows, and your agreement with the session's blind labels. Use 0.80 for labels a gate reads and 0.75 elsewhere.

**OQ-GL-8.** So far the screen tags cover MSU's offense only. Coverages (K04) describe a defense; MSU's own defense is seen on the opponent's possessions.

- Recommended: Half of the sampled possessions are opponent possessions.

**OQ-GL-9.** Every intra-cluster correlation of this pack except the game-level one is assumed. May the first labelled batch of each set (the first 10 %) be used to measure it and to re-size the rest of the set?

- Recommended: Yes. It changes how many labels are asked for, never which items count.

**OQ-GL-10.** The weekly budget is 2 h by default (R-HR-04). At 2 h a week the minimum schedule (G1-G8 on three games) takes 35 weeks and the full plan 78 weeks; at 5 h, 14 and 31 weeks; at 10 h, 7 and 16 weeks. Which rate?

- Recommended: At least 5 h a week until the minimum schedule is done: at 2 h the first gate result is eight months away and P1 cannot start before it. The order of the sets does not depend on the rate.

**OQ-GL-11.** The clock row asks 99.5 % of frames within 0.1 s. Shown with the bound at 99 %, that needs 2,416 confirmed clock instants (about 5.4 h at an assumed 8 s each). With the bound at 98.5 % it needs 808 (1.8 h). Which?

- Recommended: Time the first 100 instants. At 4 s or less keep the 2,416 (2.7 h). At more, take the 808: the clock is also checked against the play-by-play at every scoring event without any label (R-SY-01). The draw on the real pool supports both: twelve games give 2,416 instants at one per clock run, stop, window or bug return, with 2,042 effective instants after weighting. Only the last-minute stratum is short (156 of 360: twelve games hold 89 clock runs under one minute); its number is reported with its own interval and cannot be a gate of its own.

**OQ-GL-12.** The shot-type set (GS-VIS-11, 5.7 h) was order 2 and in the minimum schedule because main-camera play was to be the frame of every still draw. The stills are now rejected with one key when they show a replay or a close-up, so no gate waits for it. It was moved to order 17 and out of the minimum schedule. Agree?

- Recommended: Yes. Do its replay part (2.1 h) whenever the live-state pack needs the replay recall; the rest after the gate sets.

**OQ-GL-13.** The blind re-show is max(5 %, 60 items) per label type. Counted per set it costs 12.7 h in the full plan (4.4 h in the minimum schedule), and for small sets most items are shown twice. Count the floor of 60 per guide chapter instead, so that sets that share a chapter share it?

- Recommended: Yes. The chapters are fixed when the guide is written; until then the budget keeps the per-set figure, which is the upper value.

**OQ-GL-14.** The two tournament replays (the hold game and the 1080p source-tier game) have no clock map and no possession cut: the per-game pipeline has not run on them. Four timing sets, the substitution set and the 1080p jersey windows use the source-tier game. Run the pipeline on both replays now (no detector, the same OCR and play-by-play cut as for the other 34 recordings)?

- Recommended: Yes, before the first timing label. Until then those sets are drawn on the three core games and the replay windows are drawn over the whole recording.

**OQ-GL-15.** The officials set asks 125 calls on the three core games in assumed shares of four call kinds. The play-by-play of those games holds 122 candidates: 57 fouls followed by free throws, 39 without, 22 violations and 4 offensive fouls (12 were asked). Take the calls in their natural shares, or add a fourth game?

- Recommended: Natural shares, and add G05 for the calls only if the set is labelled at all (it waits for the officials' manual, OQ-S5 of sets_state). Offensive fouls are reported, never gated: three games hold four.

**OQ-GL-16.** The three set files carry their own open questions: OQ-V1 to OQ-V6 (sets_vision), OQ-S1 to OQ-S7 (sets_state) and OQ-T1 to OQ-T12 (sets_tactics). Each has a recommended answer. Shall they be answered in one sitting with the questions above?

- Recommended: Yes: 25 short answers beside the ones above. The ones that move hours are OQ-GL-1 (dense identity set), OQ-GL-10 (weekly rate), OQ-GL-11 and OQ-V1 (clock and box counts), OQ-S1 (control-state sample) and OQ-T3 (one focal player per possession).

**OQ-GL-17.** Decision D19 and R-VA-11 ask a held-out game register at registry/holdout_games.csv, which is in the public repo. This pack keeps the game list private: the repo holds codes G01 to G17 only. A public register of the eight registered games would give the gold games away. Where does the register live?

- Recommended: Private, beside the manifests. The repo gets its counts per season (results/gold_test/sampler.json holds them) and the hash of the register. The path in R-VA-11 is changed (follow-up FU-27).

**OQ-GL-18.** The labelling guide (docs/data/gold_v1_guide.md) is a draft. It makes your turnover rules general and adds a chapter per set, each with points for you to confirm. No label counts until its chapter has your sign-off (R-HR-15). In which order do you want to review it?

- Recommended: The general rules, the anchor-frame table and the first five chapters in labelling order (turnovers, floor points, game clock, jersey numbers, substitutions) before the first label: about 30 minutes of reading. Every other chapter when its set opens.

**OQ-GL-19.** Phase gate P0.9 asks that the labelling tool is chosen. Proposal: keep your local review tool for everything reviewed by clip (with frame stepping, a blind mode and the time per item added) and add CVAT, hosted on your Mac, for boxes, tracks and points only. Licensed video never leaves the machine. Agree?

- Recommended: Yes. The first four sets of the order need the review tool for three of them and CVAT for one (floor points).

### Questions of the vision sets

**OQ-V1.** G1 is the costliest vision set: 3,672 player boxes (7.1 h of drawing) because the "at most 0.5 % of players lost" row needs a bound at 99 %. With the bound at 98.5 % the recall row sets the size: 1,833 boxes on 367 frames, 5.0 h for the whole set instead of 9.5 h.

- Recommended: Label the first 367 frames, which is enough for recall and for the 98.5 % bound, and time them. Add the other 368 only if the first run of the person filter sits near its limit.

**OQ-V2.** No box, point or class pre-label has been measured, so every hour in this file assumes you draw and key everything yourself. The build freeze forbids running a detector on video. May a public person detector (not the system under test) propose boxes for you to correct, once the freeze allows it?

- Recommended: Yes, after a 30-frame blind pilot, and always with your own count of players keyed first. It would cut the box sets by about a third (G1 from 9.5 h to about 5.8 h).

**OQ-V3.** R-CG-03 has two limits. 294 floor-point frames (1.5 h of landmarks) meet the policy for the 90th-percentile limit. The median limit at the same strictness needs 616 frames (3.1 h).

- Recommended: Keep 294. With evenly scattered errors the two limits are nearly one statement, and the 294 frames test the tighter side.

**OQ-V4.** R-ID-16 (appearance cards) asks agreement on protective equipment, which you ruled out on 11 Nov. The identity pack records the row as dropped; the live requirements still carry it.

- Recommended: Drop the row and cut GS-VIS-06. Until then the set labels clothing only (shoes, headband, tights) and is last in the order.

**OQ-V5.** Two rows ask a plain zero that three games cannot show: non-players on the floor counted as players (R-DT-17: about 45 dead-ball stretches, bound 3.8 %) and replay recall of 99 % (R-SR-10: needs 299 replays with none missed, six games).

- Recommended: Accept the bound for R-DT-17 and the six-game replay census for R-SR-10 (2.1 h).

**OQ-V6.** No record sizes the labels of the hold game G04. Every vision set excludes it.

- Recommended: Label on G04 the gate parts only, at one third of the core counts per set (one game of three), after gold-v1.0 is frozen: about 9 h for the vision sets without the dense identity tracks.

### Questions of the state sets

**OQ-S1.** The gold-v1 text asks that every possession of the three core games is labelled for control state: about 402 possessions, 6.3 h. A seeded sample of 113 possessions (1.8 h) already meets both G6 targets under the pass rule.

- Recommended: Label the 113. The census would only move the bound from 0.85 to 0.876. The census stays where it is cheap: makes, whistles, turnovers.

**OQ-S2.** R-SY-02 says median 1.0 s and 95th percentile 3.0 s on 100 events. The G5 gate table says 98 % of events within 1 s. 100 events can show neither. 558 marked events (361 new marks, 1.2 h) settle the gate table and with it both limits of the row; 207 (0.4 h) would settle the 95th percentile only.

- Recommended: Take the 558 and read G5 by the gate table. The frames are also the timing gold that every latency figure cites.

**OQ-S3.** The lineup row R-SY-16 asks 98 % of possessions. A wrong lineup lasts a whole stint, so the test has one data point per substitution window: 35 per game. Seven games (2.0 h) can show a bound of 0.95, not 0.96; the policy bound needs about 15 games.

- Recommended: Accept seven games. Do two first (G01 and the 1080p replay, 0.6 h): they give the substitution lag that the identity pack waits for.

**OQ-S4.** Whistles are searched only while the game clock is stopped (and 3 s before each stop), about 100 windows per game, instead of listening to whole games. This rests on the rule that a referee's whistle makes the ball dead.

- Recommended: Yes. It cuts the work from about 5 h to 1.3 h. The session lists sounds it finds outside the windows as "look again"; their count is reported.

**OQ-S5.** The officials set (GS-STA-06, 3.6 h, not in the minimum) needs the officials' manual for roles, primary areas and rotations, which we do not have. One row asks a referee expert; staff are excluded. Block or charge calls: the row names 100, seven games hold about 35.

- Recommended: Label nothing of GS-STA-06 until the manual chapter is in the guide. Then start with the 125 call items, which reuse 86 calls of the whistle set. Accept 35 block or charge calls, reported with their interval.

**OQ-S6.** A hand transcript of commentary (R-AU-01, a Should row) costs about 1 h for 58 short utterances; the row names 10 minutes per source, which would be about 2 h.

- Recommended: Keep the 58 utterances and do them last, or drop the row until commentary is used by a model.

**OQ-S7.** No record sizes the state labels of the hold game G04.

- Recommended: After gold-v1.0 is frozen, label on G04 the gate parts only at the per-game counts: about 200 clock instants, 52 makes, 100 dead-ball windows, 38 possessions, 63 crossings, 186 play-by-play events, 35 substitution windows: about 3 h.

### Questions of the tactics sets

**OQ-T1.** The possession census (GS-TAC-08, one quick look at every possession of five games, 3.6 h) gives the where-to-look keys that six later tactics sets draw from. Do it right after the screens tagging, before the other tactics sets?

- Recommended: Yes. The order of the index already puts it at 19, right after the screens.

**OQ-T2.** Turnovers: 40 items of gold v0 were decided by the session alone and 25 exhibition items rest on captions. Confirm the 40 and redo all 25?

- Recommended: Yes. It is 65 items, about 55 minutes, and it finishes the only gold that exists.

**OQ-T3.** Cuts, relocations and help actions: tag one focal player per possession, drawn by the tool, instead of all ten players?

- Recommended: Yes. Everything of the focal player is tagged, so recall and precision can still be read. All ten would cost four to five times more.

**OQ-T4.** Many rows name 100, 200 or 300 labels. The first stage takes 86 to 135 (a tolerance of 0.10 instead of about 0.06). Accept that for the first stage?

- Recommended: Yes. Each record prices the step up to the named number.

**OQ-T5.** Rows that ask "at least 50 per cut, primitive or family": no class reaches 125 on five games except perhaps closeouts and post-ups. Score pooled groups and report the classes?

- Recommended: Yes. A class is scored alone from 125 instances; below that it is listed with its interval.

**OQ-T6.** Sets, zones and presses are labelled by public coaching names only. The pick list is frozen after the first 40 chances. Agree?

- Recommended: Yes. MSU's own call names need staff, who are excluded for now.

**OQ-T7.** Switches are labelled clean or late. Hard against soft is left open until MSU staff agree on its meaning (owner decision of 25 Oct, OD-6). Agree?

- Recommended: Yes.

**OQ-T8.** A mismatch needs a rule that film can apply. Proposal: the two players are in position groups two apart on the public roster, or their listed heights differ by 0.10 m or more. Agree?

- Recommended: Yes. The rule is written into the guide; the two mismatch rows are reported, not scored.

**OQ-T9.** Three timing rows ask 80 to 100 ms, which is two to three frames. One hand mark is good to one frame. Mark every such frame twice, blind (GS-TAC-13, 1.25 h for the second marks)?

- Recommended: Yes. Without the second mark the rows cannot be read at all.

**OQ-T10.** Fakes, lobs, deflections, dribble-move types, scheme changes and presses are rare. Scoring them needs 500 to 700 more possessions looked through, each. Leave them as reported numbers until a detector exists or more games are in gold?

- Recommended: Yes.

**OQ-T11.** Bench counts on 6 games instead of the 20 the row names, and the whole bench and coach set (GS-TAC-14) dropped first if hours run short?

- Recommended: Yes. It is the first cut of the cut list.

**OQ-T12.** The assist audit (R-DQ-17) compares credited assists with what the film shows. That needs a video rule for an assist, written before the first basket is keyed. Write it now?

- Recommended: Yes. The guide carries a proposal for you to correct.

## 18. Follow-up edits outside this page

A row whose named sample the statistics do not support keeps its target. What changes is the sample it names and the way a pass is read. Every proposed wording below is for the keeper pass of the live requirements; the numbers come from the set that serves the row (n.named_n of its record, re-run by the lint).

**Live requirements (for the keeper pass).**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-01 | gold-v1 definition (detection and tracking section) | 3 games and 1 unseen game; 2,000 player-frames; 200 frames of floor points; every possession of the 3 games labelled | Gold-v1 is the label sets of config/gold_v1: 3 core games, 1 hold game, 3 extra games, 9 clock-only games and 1 source-tier replay. Each set states its labels, its clusters and the bound it supports. | each round number was examined: 2,000 player-frames cannot show a swap, 200 floor frames fall short of the gate tolerance, and every possession is more than G6 needs (statistics.round_numbers_examined) | OQ-GL-3 |
| FU-02 | gate tables G1 to G8 | a target with no pass rule | A gate passes when the one-sided 95 % lower bound is at or above the target minus min(1 - target, 0.05). The point estimate and the gold version are printed beside it. | with no tolerance a system exactly at its target passes in 5 % of runs | OQ-GL-2 |
| FU-03 | R-ID-01 and the identity sample of the gold-v1 definition | 0 swaps on 2,000 player-frames | 0 swap events on hand-verified tracks of 6 games x 20 live minutes, reported with its exposure and the bound of 1.0 swap events per game. The 1,862 player-frames balanced over the seven slices carry the coverage per slice only. | a sparse frame sample hits a 2-frame swap with probability 0.2 % | OQ-GL-1 |
| FU-04 | R-ID-02, exceptions column | n >= 200 per orientation slice | 405 player-frames per slice for the recall gate; 266 per slice for identity coverage; the on-the-floor slice is reported with its interval (about 60 exist on three games). | 200 per slice support a tolerance of 4.6 points at 0.97, not the 3 the gate has |  |
| FU-05 | R-CG-03 | >= 200 frames from >= 3 arenas | 294 frames from the three core games. The 90th-percentile limit is the gate; the median and the figure per arena are reported with their intervals. | 200 frames support 6.3 points on the 90th-percentile limit; the median at the same strictness would need 616 | OQ-V3 of sets_vision |
| FU-06 | R-SR-01 and the G5 gate table | the row says 99.5 % of frames within 0.1 s; the gate table says clock exact >= 99 % | One wording: 99.5 % of sampled clock instants within 0.1 s, shown with the lower bound at 99 % on 2,416 instants (one per clock run on twelve games). | the two texts differ, and a label per frame is neither possible nor needed | OQ-GL-11 |
| FU-07 | R-SY-02 and the G5 gate table | the row says median 1.0 s and 95th percentile 3.0 s on 100 events of game 1; the gate table says 98 % within 1 s | Gate: 98 % of 558 marked events within 1.0 s, lower bound at 0.96, on the three core games and the source-tier replay. The median and the 95th percentile are reported. | 100 events can show neither reading | OQ-S2 of sets_state |
| FU-08 | R-MB-04, R-VA-10, R-SY-02, R-CO-02, R-PC-23 and decision K07 | labels on "game 1" and "game 2" (the two tournament replays) | the three core games and the source-tier replay | one of the two replays is the unseen hold game and cannot carry development labels | OQ-GL-4 |
| FU-10 | R-ST-10 and the journals of five grammar files | at least 50 instances per class from at least 5 games | A class is scored on its own from 125 instances. Below that it is reported with its interval. Rare classes are pooled into the groups the set names. | 50 instances can show a failure, not a pass (tolerance 0.152) | OQ-T5 of sets_tactics |
| FU-12 | R-HR-06 | 5 % of past items are shown again blind | the larger of 5 % and 60 items per guide chapter | 59 re-shows with no disagreement are the fewest that bound self-agreement at 95 % | OQ-GL-13 |
| FU-13 | R-HR-10, R-HR-14, R-RF-14, R-MD-27 and the defense grammar | kappa between two labellers or two coaches (0.75, 0.6) | the owner's agreement with himself on blind re-shows and his agreement with the session's blind labels, on at least 100 shared items; 0.80 for labels a gate reads, 0.75 elsewhere | there is one human labeller | OQ-GL-7 |
| FU-14 | R-SY-16 | 98 % of possessions of the pilot games | 98 % of substitution stints on seven games (259 stints), shown with the lower bound at 0.95 | a wrong lineup lasts a whole stint, so the test has one data point per stint | OQ-S3 of sets_state |
| FU-15 | R-DT-17 | 0 non-players counted as players | 0 of the non-players on the floor in about 45 dead-ball stretches of the core games; the row is reported with the bound of 3.8 % | a plain zero has no meaning without its exposure | OQ-V5 of sets_vision |
| FU-16 | R-VI-04 and R-SR-10 | >= 98 % of replay segments found; replay recall >= 99 % | 0 missed of the 299 replay segments of six games | three games hold about 150 replays; 99 % needs 299 with none missed | OQ-V5 of sets_vision |
| FU-17 | R-ID-16 | appearance cards with protective equipment | drop the row | the owner ruled protective equipment out on 11 Nov 2026 | OQ-V4 of sets_vision |
| FU-18 | R-CO-01, R-CO-02 and R-CO-03 | limits of 80 to 100 ms on 100 or 200 hand labels | 125 items each; every time is the mean of two blind marks | 80 ms is 2.4 frames at 30 frames per second; one mark is good to one frame | OQ-T9 of sets_tactics |
| FU-19 | gate targets "calibrated on the first three labelled games" and the journals of the screens, composition, transition and defense grammar | a value is fitted on gold | fitted on development games, drawn outside the register and labelled by the same guide; checked on gold | gold is never tuned on (R-HR-07) |  |
| FU-20 | R-ST-05 and R-ST-13 | 300 MSU chances; top-1 at least 80 %; a gain of 3 points | 125 chances first, read with the lower bound at 0.70. The 3 points of R-ST-13 are reported: 300 chances can show 5.6 points at best. | as a point rule 300 chances pass a matcher at exactly 80 % in 53 % of runs | OQ-T4 of sets_tactics |
| FU-21 | R-RF-08 | 100 block or charge calls with the arc distance to 0.15 m | 35 calls from seven games, reported with their interval | the feed does not code these calls, and a clicked point is good to about 0.1 m | OQ-S5 of sets_state |
| FU-22 | R-EV-24, R-EV-25, R-DF-05, R-DF-12, R-DF-18 and the 200 possessions of the transition rows | named counts of rare events (200 fakes, 100 lobs, changes of scheme, presses, breaks) | reported on what five games hold, until a detector exists or more games are in gold | such events cannot be drawn at will: each would need 500 to 700 more possessions looked through | OQ-T10 of sets_tactics |
| FU-27 | R-VA-11 and decision D19 | the held-out register is registry/holdout_games.csv | the register is private, beside the manifests; the repo holds its counts per season and its hash | a public register gives the gold games away | OQ-GL-17 |

**Decision records.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-09 | K04 and R-DF-16 | fine coverages are shown once accuracy is at least 75 % on 300 screens from 5 games | once the one-sided 95 % lower bound of fine-coverage accuracy on the 300 screens is at or above 0.65. Fine classes are reported one by one and never gated one by one. | as a point rule a classifier at exactly 75 % passes in 53 % of runs | OQ-GL-5 |
| FU-11 | K16 and R-DF-08 | reaction onset checked on 100 labels | 125 labels, each onset marked twice, blind | 100 fall just short of the class tolerance, and one mark is good to one frame only | OQ-T9 of sets_tactics |

**Other baselines of the repo.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-23 | config/identity_pack.yaml gold_sample | at least 5 games; at least 20 crossings per game; ShotTracker ids replace hand labels if staff share them | 6 games; 32 crossings per game (R-ID-06 at 0.95 needs 188 in all); the ShotTracker sentence removed | 5 x 20 minutes bound the rate at 1.2 swap events per game; staff data are excluded (OD-GL-4) |  |
| FU-24 | config/state_machine.yaml, shot-clock status | the value off is written without quotes, so YAML reads it as false | quote it | the lint of this pack has to normalise it |  |
| FU-25 | config/movement_grammar/screens.yaml | 11 of the 35 screen types of the owner's tool have no item of that name (slot, horns, pistol, empty, logo, gortat, zoom, chin, floppy, gut, runner) | add the items, or map each to the item that covers it | the tags are the truth the grammar is checked against (enums.maps.screen_type_to_grammar) |  |

**This repo.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-26 | config/gold_v1 records | several parts are sized from assumed event rates; the pool showed other counts (about 210 dead-ball windows, not 400; 122 call candidates; 58 turnover rows; 62 free-throw trips) | re-size those parts to the counts found, in pack 0.1.1, before the manifests are registered | results/gold_test/README.md section 2 |  |
| FU-28 | results/w3_intake/made_basket_lag.md | names a video file and a provider game id | replace both by a game code | hygiene; the file is older than this pack and was not edited by it |  |
| FU-29 | config/gold_v1/sets_tactics.yaml | 83 fields are typed as code with their values in text | move the lists to core.enums, as was done for the vision and state files | the lint cannot hold a list that is text |  |

**Tools and pipeline.**

| Id | Where | Now | Proposed wording | Why | Question |
|---|---|---|---|---|---|
| FU-30 | the local review tool and CVAT | no frame stepping, no blind mode, no time per item; CVAT is not installed | add the three to the review tool; install CVAT locally; enter both licences in the licence register before the first label | protocol.tools.requirements; R-HR-14 | OQ-GL-19 |
| FU-31 | the per-game pipeline | the two tournament replays have no clock map and no possession cut | run the pipeline on both (no detector) | the hold game and the source-tier game cannot carry video times until then | OQ-GL-14 |

The full list of numbers the requirements name, 80 of them, is with each set in `docs/data/gold_v1_sets.md` ("Numbers the requirements name, examined"). The table above holds the ones that need a new wording.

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
