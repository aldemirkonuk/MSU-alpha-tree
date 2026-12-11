# Gold-v1 labelling plan: evidence (baseline 7, pack 0.1.2, 11 Dec 2026)

Aggregates only. No game key, no game date, no video time and no label is in this folder.
Manifests with real game keys and video times are private (`~/MSU-Alpha-3-private/work/gold_2026-11-11/evidence/manifests/`).

| File | What it holds | How it is made |
| --- | --- | --- |
| `sampler.json` | The game draw, targets against filled per stratum and per game code, the game codes each part lies on, counts found in the pool, hashes | `tools/specgen/gold/sampler.py --build` |
| `budget.json` | Labels and hours per set and per pass, both schedules, the order, the cut list | `tools/specgen/gold/gllib.py --budget results/gold_test/budget.json` |

Tests: `python -m pytest tests/gold -q -p no:cacheprovider` (225 pass with the private pool and research files). `tests/gold/test_review1.py` holds one test or more per finding of review loop 1; each fails on pack 0.1.0. It also holds the tests of the two findings of the independent check of 4 Dec (gold v0 games in the development pool; two records changed against the owner's answers before he was asked). `tests/gold/test_v012.py` holds the tests of pack 0.1.2 (the two recordings added on 11 Dec, set_index games, the break-even share of the identity exposure); each fails on pack 0.1.1.

Pages made from the pack and from these two files (`tools/specgen/gold/gen_doc.py`; `--check` holds them to the pack):

| Page | What it is |
| --- | --- |
| `docs/data/gold_v1_plan.md` | The plan for a check-in: totals, the first ten hours, the order, the games, every test with its labels, the sets in short, statistics, quality control, freeze, cut list, open questions, follow-up edits |
| `docs/data/gold_v1_guide.md` | The labelling guide of phase gate P0.9, a draft for the owner's review: general rules, anchor frames, one chapter per set |
| `docs/data/gold_v1_sets.md` | The full record of each of the 33 sets (reference) |

## 1. The plan can be drawn on the real pool

- **Pool:** 38 recordings of 37 games: the 36 of the draw and 2 added on 11 Dec 2026 (59.94 fps). 33 have a clock map and a possession cut; the two added ones have neither yet.
- **Games drawn (seed 20261202):** 3 core, 1 hold, 3 extra, 9 light, 1 source tier (codes G01 to G17).
- **Gold v0 is gold too:** its 202 frozen turnover items lie on 11 recordings. Four have a code above (G05, G11, G13, G15). The other 7 are interim games (G18 to G24): held out, in the register, and nothing new is labelled on them.
- **Development pool:** the 12 recordings left (G25 to G36): 5 holdout games (3 home, 1 away, 1 neutral; three venues) and 7 training games (3 home, 4 away). No development game holds a gold item of gold-v1 or of gold v0; the sampler refuses to build otherwise.
- **Added after the draw (pack 0.1.2, owner answer of 11 Dec 2026 to OQ-GL-21):** G37 is held out (role `frame_rate_tier`). It is a second recording of the game G05, so it adds a recording to the register and no game; no label set draws from it yet. G38 is an eighth training game of the development pool. Neither took part in a draw: no code from G01 to G36 changed, and all 25 manifest hashes of pack 0.1.1 are reproduced.
- **The first split of 4 Dec is replaced:** it had 19 development games, 7 of them with gold v0 items. Codes from G18 on changed; `versioning.holdout_log` HL-02 in the pack holds the recode table.
- **Rule met in full:** 39 core triples meet every condition that can be checked; none had to be dropped.
- **Core games:** one home, one away, one neutral; three venues; three scorebug layouts; three thirds of the season.
- **Clock games:** all six layout families of the pool are among the twelve.
- **Tactics games:** three of the five are home games (R-DQ-17 asks three).
- **D19 register:** 25 held-out recordings of 24 games (17 coded, 7 interim, and G37, the second recording of G05): 22 of 33 games of 2025-26 (66.7 %) and 2 of 4 of 2026-27 (50 %; 2 of 3 before the training game G38 joined). Pack 0.1.0 registered 7 and left the nine clock games out.
- **Not checked yet:** jersey pairings. They are recorded nowhere; the kit labels of GS-VIS-03 settle them before the list is registered.

64 parts are reported: 49 are drawn or are a census (8 of them short), 1 is drawn over a whole recording, 4 strata wait for detections and 10 entries ride on other sets.

## 2. What the pool showed against what the records assumed

| Quantity | Found | Assumed | What follows |
| --- | --- | --- | --- |
| Clock runs per game | median 96 (66 to 216) | 200 | 2,416 clock instants still fit on twelve games (1,354 runs), with 228 further instants in the longest runs |
| Clock runs under one minute, twelve games | 89 | 360 instants wanted | The tenths stratum holds 156; the rest goes to the other strata |
| Design effect of the clock draw | 2.254 (weights 1.779, several instants in a run 1.266) | 1.184 | 1,072 effective instants, not 2,042: an instant stands for the seconds of its run. The row is read at 98.75 %, not 99 % (2,040 would be needed) |
| Share of visible seconds in the last minute | 2.2 % | 7 % | Planned shares alone would have cost a design effect of 1.30 |
| Dead-ball windows on the bug per game | median 52 (28 to 54) | 100 | About 210 windows on four games, not 400: about 0.6 h less |
| Call candidates, three core games | 122 (57 with free throws, 39 without, 22 violations, 4 offensive fouls) | 125 in fixed shares | 105 of 125 found; offensive fouls 4 of 12 |
| Fouls on the seven games of the scan | 244 | 250 | Block-or-charge scan is 6 short |
| Made field goals per timing game | median 52 (47 to 57) | 52 | 208 makes, as planned |
| Free-throw trips with a make, four games | 62 | 65 | 3 short |
| Turnover rows, three core games | 58 | 66 | The census is smaller |
| Substitution windows per game | median 37 (32 to 44) | 35 | 260 windows on seven games, not 245 |
| After-timeout possessions, six games | 82 | 98 on seven | In line once the seventh game has a cut |
| Possessions per game | median 138 (118 to 147) | 135 | The census holds 671 on five games (675 planned) |
| Discontinuity candidates, core games | 1 with live play removed, 160 with dead time removed | 59 wanted | The replays cut dead time, almost never play |
| Running clock inside the still frame | 96 % | not stated | 4 % of live play lies in hidden stretches the bug does not pin |
| Turnover rows with a steal, fifteen coded games with a play-by-play | 164 (32 on the core games) | not counted | Live-ball recall is gated on these rows (132 needed), not on gold v0 |
| Play-by-play shot rows with a coordinate, five tactics games | 477 of 594 (204 three-point tries) | not counted | The 86 shot spots of the M1 check are drawn from them |
| Crossings in fully labelled possessions | 98 of 198 | about 80 of 188 | A plain random sample now; 98 need one mark less |
| MSU shooters with 10, 20, 30 jump shots on the six identity games | 6, 5, 3 | not counted | The first games on which repeatability of a jump-shot measure can be read |
| Coded gold games that can give a single item | 16 kit labels, 16 opening tips, 30 halves | 36, 35 and 60 on the whole pool | Recordings without a gold-v1 code (interim and development games) give no label of gold-v1 |

## 3. What waits

- **Pipeline state:** the two tournament replays (hold game G04, source-tier game G17) have no clock map and no possession cut. Their manifests carry play-by-play rows or whole-recording windows only.
- **The held-out 59.94 fps recording G37:** no label set draws from it. Which frame-critical parts of the G05 game are labelled on it is sized in a later version, after the pipeline has run on it and the two recordings of the game are mapped in time (pack to-do TD-15).
- **After P1 detections:** crossings per dense block, the balanced orientation slices, the encounter and chain-boundary windows of the identity set, and the top-up of rare pose slices. `sampler.json` says how each is filled.
- **Derived:** team labels, post actions, named-spot checks, timing marks, bench and coach clips ride on other sets; appearance cards wait for the box score.

## 4. Budget

Active hours are the owner's time. Clock hours add 15 % overhead and the blind re-show (5 %, at least 60 items per set).

| Schedule | Sets | Active h | Re-show h | Clock h | Weeks at 2 h | at 5 h | at 10 h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum (G1 to G8 on three games, and the first truth of the build) | 16 | 54.24 | 4.24 | 66.6 | 33.3 | 13.3 | 6.7 |
| Minimum, gate parts only | 16 | 46.22 | - | 56.7 | 28.4 | 11.3 | 5.7 |
| Full plan | 32 | 119.84 | 12.28 | 150.1 | 75.0 | 30.0 | 15.0 |
| The hold game, after the freeze (in neither schedule) | 14 | 9.95 | - | 11.4 | 5.7 | 2.3 | 1.1 |
| Stage 2, on its trigger (in neither schedule) | 2 | 5.13 | - | - | - | - | - |

- **Pack 0.1.2 (11 Dec 2026):** no hour changed. The two added recordings carry no label set, the set_index games values feed the build-rule table only, and the identity set keeps 6 x 25 clock minutes (it is re-sized only if the counted main-camera share is below 0.841).
- **Before review loop 1 (pack 0.1.0):** minimum 15 sets, 56.65 h active, 69.5 h on the clock; full 33 sets, 124.44 h, 155.8 h. The hold game and stage 2 had no line.
- **The shot-type set (GS-VIS-11, 5.73 h) is outside the minimum,** at order 17, as the owner accepted on 3 Dec (OQ-GL-12). With it inside, which is the open question OQ-GL-23, the minimum would be 17 sets, 59.97 h active, 4.53 h of re-show and 73.5 h on the clock: 36.7, 14.7 and 7.3 weeks.
- **Replay recall** is read as the owner accepted on 3 Dec (OQ-V5): none missed on the six-game census (299 needed, about 300 held). Reading it as a share with looser bounds (96.5 % and 95 %) is the open question OQ-V7.
- **Per area (before the credits):** vision 41.58 h, state 27.17 h, tactics 52.39 h.
- **Shared passes:** 9; they hold 55.93 h of the work. No work item lies in two passes (the lint refuses it).
- **Overlap credits:** 0.78 h (OC-1), 0.53 h (OC-2).
- **Cut list:** 12 cuts (14.8 h, one of them already taken by the owner: GS-VIS-06) and 3 reductions, each of which loosens a bound.
- **Build rule:** `build_rule` in `budget.json` gives, per set, the accuracy tier it serves and the games that tier needs. No set has the games for its tier at the policy.

## 5. Reproduce

- Same pool and seed give the same hash: `reproducibility_hash` in `sampler.json`.
- The synthetic pool gives `synthetic_reproducibility_hash` on any machine; `tests/gold/test_sampler.py` checks it.
- A changed record changes the draw. Run both commands above again, then `tools/specgen/gold/gen_doc.py`, then the tests.

## 6. What is not done

- **Eight parts are still short of their count** (sampler.json, `short`): free-throw makes 62 of 65, dead-ball windows 139 of 400, calls 105 of 125, the block-or-charge scan 244 of 250, the possession census 671 of 675, other changes 78 of 86, after-timeout possessions 82 of 98, the turnover census 58 of 66. Review loop 1 re-sized the parts its findings named; these eight are follow-up FU-26 and are re-sized before the manifests are registered.
- **No label exists beyond gold v0.** This folder proves that the plan can be drawn and what it costs, not that a gate passes.
- **Every seconds-per-item figure except turnovers and screen tags is assumed.** Each record says when it is timed; `seconds_spent` is stored with every label from the first one.
- **The guide is a draft.** No label counts until its chapter has the owner's sign-off (R-HR-15).
