# Gold-v1 labelling plan: evidence (baseline 7, pack 0.1.0, 2 Dec 2026)

Aggregates only. No game key, no game date, no video time and no label is in this folder.
Manifests with real game keys and video times are private (`~/MSU-Alpha-3-private/work/gold_2026-11-11/evidence/manifests/`).

| File | What it holds | How it is made |
| --- | --- | --- |
| `sampler.json` | The game draw, targets against filled per stratum and per game code, counts found in the pool, hashes | `tools/specgen/gold/sampler.py --build` |
| `budget.json` | Labels and hours per set and per pass, both schedules, the order, the cut list | `tools/specgen/gold/gllib.py --budget results/gold_test/budget.json` |

Tests: `python -m pytest tests/gold -q -p no:cacheprovider` (166 pass with the private pool and research files; 156 pass and 10 skip without them).

Pages made from the pack and from these two files (`tools/specgen/gold/gen_doc.py`; `--check` holds them to the pack):

| Page | What it is |
| --- | --- |
| `docs/data/gold_v1_plan.md` | The plan for a check-in: totals, the first ten hours, the order, the games, every test with its labels, the sets in short, statistics, quality control, freeze, cut list, open questions, follow-up edits |
| `docs/data/gold_v1_guide.md` | The labelling guide of phase gate P0.9, a draft for the owner's review: general rules, anchor frames, one chapter per set |
| `docs/data/gold_v1_sets.md` | The full record of each of the 33 sets (reference) |

## 1. The plan can be drawn on the real pool

- **Pool:** 36 recordings; 33 have a clock map and a possession cut.
- **Games drawn (seed 20261202):** 3 core, 1 hold, 3 extra, 9 light, 1 source tier (codes G01 to G17).
- **Rule met in full:** 39 core triples meet every condition that can be checked; none had to be dropped.
- **Core games:** one home, one away, one neutral; three venues; three scorebug layouts; three thirds of the season.
- **Clock games:** all six layout families of the pool are among the twelve.
- **Tactics games:** three of the five are home games (R-DQ-17 asks three).
- **D19 register:** 7 of 33 games of 2025-26 (21 %) and 1 of 3 of 2026-27.
- **Not checked yet:** jersey pairings. They are recorded nowhere; the kit labels of GS-VIS-03 settle them before the list is registered.

58 parts are reported for 33 sets: 44 are drawn or are a census (8 of them short), 1 is drawn over a whole recording, 4 strata wait for P1 detections and 9 entries ride on other sets (one of them, the appearance cards, waits for the box score).

## 2. What the pool showed against what the records assumed

| Quantity | Found | Assumed | What follows |
| --- | --- | --- | --- |
| Clock runs per game | median 96 (66 to 216) | 200 | 2,416 clock instants still fit on twelve games, with 141 second instants of a run |
| Clock runs under one minute, twelve games | 89 | 360 instants wanted | The tenths stratum holds 156; the rest goes to the other strata |
| Weighting design effect of the clock draw | 1.183 | 1.184 | 2,042 effective instants; 2,040 are asked |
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

## 3. What waits

- **Pipeline state:** the two tournament replays (hold game G04, source-tier game G17) have no clock map and no possession cut. Their manifests carry play-by-play rows or whole-recording windows only.
- **After P1 detections:** crossings per dense block, the balanced orientation slices, the encounter and chain-boundary windows of the identity set, and the top-up of rare pose slices. `sampler.json` says how each is filled.
- **Derived:** team labels, post actions, named-spot checks, timing marks, bench and coach clips ride on other sets; appearance cards wait for the box score.

## 4. Budget

Active hours are the owner's time. Clock hours add 15 % overhead and the blind re-show (5 %, at least 60 items per set).

| Schedule | Sets | Active h | Re-show h | Clock h | Weeks at 2 h | at 5 h | at 10 h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum (G1 to G8 on three games) | 15 | 56.65 | 4.38 | 69.5 | 34.8 | 13.9 | 7.0 |
| Minimum, gate parts only | 15 | 50.17 | 3.9 | 61.6 | 30.8 | 12.3 | 6.2 |
| Full plan | 33 | 124.44 | 12.69 | 155.8 | 77.9 | 31.2 | 15.6 |

- **Per area (before the credit):** vision 43.94 h, state 27.26 h, tactics 54.05 h (screens alone 16.39 h).
- **Shared passes:** ten; they hold 59.1 h of the work. No work item lies in two passes (the lint refuses it).
- **Overlap credit:** 0.78 h. The identity set and the pose set would both key the slice of the same player-frames.
- **Cut list:** 12 cuts save 15.2 h and cost 31 rows, none of them a gate row. 3 reductions save up to 11.1 h and each loosens a bound.

## 5. Reproduce

- Same pool and seed give the same hash: `reproducibility_hash` in `sampler.json`.
- The synthetic pool gives `synthetic_reproducibility_hash` on any machine; `tests/gold/test_sampler.py` checks it.
- A changed record changes the draw. Run both commands above again, then `tools/specgen/gold/gen_doc.py`, then the tests.

## 6. What is not done

- **Records are not re-sized to the counts found.** Section 2 lists them; the re-size is follow-up FU-26 of the plan page (pack 0.1.1, before the manifests are registered).
- **No label exists beyond gold v0.** This folder proves that the plan can be drawn and what it costs, not that a gate passes.
- **Every seconds-per-item figure except turnovers and screen tags is assumed.** Each record says when it is timed; `seconds_spent` is stored with every label from the first one.
- **The guide is a draft.** No label counts until its chapter has the owner's sign-off (R-HR-15).
