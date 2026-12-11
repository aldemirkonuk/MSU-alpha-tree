> Export of the live requirements document (Claude Docs), main tab only.
> Revision 924, exported 11 Dec 2026 (signed baseline: revision 759; keeper batch 4 applied 11 Dec 2026).
> The live document is the source of truth; this copy is regenerated after each keeper batch.

# MSU Basketball CV — Master Requirements Brainstorm (v1)

Signed baseline: revision 759, signed by Aldemir on 3 Dec 2026 when he lifted the build freeze; later revisions keep the text in line with the specification packs.

Oct 17, 2026 · @Aldemir

## How to read this

This lists every requirement we can think of, from the first data row to the final win probability. It is grouped by pipeline stage only; nothing is ranked, weighted or cut yet. Ranking is the next step.

| Term | Definition in this project |
| --- | --- |
| Possession | Starts when a team gains control of the ball and ends only when the other team gains control (or the period ends). Offensive rebounds and shot-clock resets do not end it. |
| Chance | One shot-clock cycle inside a possession. A possession with two offensive rebounds has three chances. Each chance records its start shot clock (30 s, or 20 s after an offensive rebound in men's college). |
| Action | One building block: a screen, handoff, cut, drive, post entry, pass or dribble move. |
| Set | A named, designed sequence of actions with a start alignment, ordered phases and counters (taxonomy section). |
| Set instance | One set as run in a game: start time, phase times, end time, outcome. |
| Motion | How a set unfolds live, including counters when the defense takes the first option away. |
| Scheme state | The defense's structure at one second: man, a named zone, press, switching, junk. It can change inside a chance. |
| Coverage | How the defense answers one action: switch, drop, hedge, ice, trap, under, over. |
| Configuration | The positions of all 10 players at one instant, in the coordinate frames of the geometry section. |
| Possession value (EPV) | Expected points of the possession at that instant. |
| Ball-handler frame | Coordinates measured from the player holding the ball; reset on every pass. |
| Units | Metres, centimetres, seconds, milliseconds, degrees; no feet anywhere in the system. |

## Requirement format

Every requirement is one row with an ID, a tier and its metadata, so anyone can see what is produced and how it is proven. Added 18 Oct 2026; nothing else in this doc was removed or reworded.

| Tier | Meaning | If its test fails |
| --- | --- | --- |
| Shall | Required. Its phase cannot be signed off until the test passes. | Phase blocked; failure analysis written; fix queued |
| Should | Wanted; adds quality or evidence. | Failure analysis written and logged; phase may still close; re-checked at the next phase gate |

No other tier words (must, could, may) are used in requirement rows.

| Metadata field | What it holds | Example |
| --- | --- | --- |
| ID | R-area-number, never reused | R-ID-03 |
| Tier | Shall or Should | Shall |
| Product | The exact output and its grain (per frame, per second, per chance, per game) | player\_id + confidence per detection per frame |
| Unit | SI unit, label set, count or probability | m; s; degrees; label; 0–1 |
| Exceptions | Where it does not apply or applies differently, and what is written instead | Replay frames: no identity output; frame marked replay |
| Test | Pass condition with a number, the sample, and the check | ≥ 98% correct on gold-v1 (2,000 player-frames, 3 games) |
| Source → feeds | Input data, then the layer or hypothesis that uses it | PBP lineups → identity, H5 |

**Area codes:** FD foundation · MD global metadata · ID identity · VI video ingest · CG court geometry · DT detection and tracking · BL ball · SY sync and possessions · TR transition · EV events · RF referees and whistles · ST actions and sets · DF defense · VL value · CH chemistry and coaches · CX context · PL physical load · CO cognition · AU audio · OS opponent scouting · EN engineering · RG rights and governance · PR prediction · MK markets · HR human review · VZ visualization · CS compute and storage · VA validation · GT vision gates · HY hypotheses · RR run records · CD coordination.

**Rules for every row**

- A number marked (proposal) is a starting target, calibrated on the first three labelled games; every change is logged with date, old value, new value and reason.
- A requirement is met only when its test has run and its run record says pass; a claim without a run record does not count.
- Every requirement feeds at least one layer or hypothesis; one that feeds nothing is flagged for review, never silently dropped.
- Add-only: a correction is a new row that supersedes the old one by ID, with the reason; the old row stays.
- Units: metres, centimetres, seconds (milliseconds for reaction times), degrees, m/s, m/s², points; no feet anywhere.
- Gold sets (hand-labelled test samples) are frozen and versioned (gold-v1, gold-v2) and are never used for training.

## Phase gates: entry, exit, handoff

Each phase starts only when the phase before it has handed over its outputs, and ends only when every Shall row in its areas has a passing run record. Phase tags on individual rows come later; this table is the contract between phases.

| Phase | Starts when | Ends when | Hands over |
| --- | --- | --- | --- |
| P0 Foundation | Aldemir signs off the requirements and lifts the build freeze in `coord/PROTOCOL.md` | All FD, MD, RG, EN and CS Shall rows pass; court constants verified against the current NCAA men's rulebook; gold-v1 labelling protocol written | Game registry, rosters with jersey numbers, verified court config, license register, gold-v1 plan |
| P0m Market collection (parallel) | Immediately at P0 start, before the first 2026-27 game (season tips in early November) | Never ends; checked weekly: every MSU and Big Ten game has pre-game, first-half and prop snapshots | Timestamped line and price snapshots |
| P0p Play-by-play track (parallel) | P0 registry done | Possession and chance tables built from PBP for every D-I game in scope; H3, H4, H10 baselines run | Population-scale baselines and priors that need no video |
| P1 Vision, gates G1 to G8 | P0 done; at least 3 games on Drive with intake passed; gold-v1 labelled | G1 to G8 each pass on gold-v1, in order, and still pass on one unseen game | Per-frame tracks with identity, team, ball state and court position |
| P2 Events and possessions | G1 to G8 pass | SY, TR, EV and RF Shall rows pass | Possessions, chances, events, whistles |
| P3 Actions and sets | P2 done; templates written for the top 5 MSU set families | ST Shall rows pass on labelled possessions | Action and set-instance tables |
| P4 Defense (parallel with P3) | P2 done | DF Shall rows pass, including per-second scheme labels | Matchups, coverages, scheme states |
| P5 Value | P3 and P4 done | VL and CH Shall rows pass; value model calibrated | Possession value per instant; credit per action and player |
| P6 Prediction | P5 done (a PBP-only baseline may start after P0p) | PR Shall rows pass on walk-forward and the held-out 2025-26 season | Probabilities for every layer, with uncertainty |
| P7 Markets | P6 done and at least one season of collected market data | MK Shall rows pass; closing-line value measured | Edge reports per market |
| P8 Product | P7 done, or Aldemir decides earlier; RG rights gate passed | Pitch deliverable accepted by Aldemir | MSU-facing outputs |

**Rules across phases**

- A downstream phase that finds an upstream error reopens that upstream gate; the fix is re-tested on every gold set before work continues.
- Every new model version re-runs all gold-set tests of its own phase and earlier phases (regression check); a drop beyond the tolerance blocks the release.
- Parallel tracks (P0m, P0p, P3 with P4) share the same registry IDs and metadata, so their outputs join without rework.

**P0 Foundation, step by step (the biggest phase; everything else rests on it)**

| Step | Produces | Done when |
| --- | --- | --- |
| P0.1 Rules | Rulebook config with citations: court, shot clock and every reset rule, fouls and bonus, timeouts and media timeouts, overtime, jump ball and arrow | Every value cites a rule number; Aldemir marks it verified |
| P0.2 Registry | Game registry for every game in scope (MSU 2021-22 onward, opponents' games used for scouting) | R-FD-01, R-FD-02, R-FD-09 pass |
| P0.3 Rosters | Rosters with jersey-number history for MSU and every opponent with footage | R-FD-03 passes |
| P0.4 Player and coach cards v1 | Every card field filled or marked "not public", with source and date | R-PC and R-CC Shall rows pass |
| P0.5 External data | PBP, shot locations, ratings, lines and referee lists pulled, raw copies stored, data contracts passing | R-DQ Shall rows pass on all pulled tables |
| P0.6 Pre-game card | Frozen pre-game record schema and the first cards for upcoming games | R-CX-18 passes on 3 upcoming games |
| P0.7 Rights and licenses | License register complete; rights rules written | R-RG-01 to R-RG-08 pass |
| P0.8 Storage and run records | Drive layout, schemas, run-record format | R-EN-01, R-EN-07, R-RR-01 pass on a dry run |
| P0.9 Gold-v1 protocol | Labelling guide, label tool chosen, game list for gold-v1 | Guide reviewed by Aldemir; tool in the license register |
| P0.10 Vocabulary | Every term used in templates defined in metres, degrees and seconds | R-MD-10 passes |

## Run records and failure analysis

Every test the runner session executes writes a full record, pass or fail, and every miss comes with an analysis of where and why it failed; this is the material the model improves from. Files go to `results/<task>/` in the repo; clips and large files go to `MyDrive/MSU-Alpha-3/reports/failures/<task>/`.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-RR-01 | Shall | Run record adds config hash, stage output keys of every input and output, and the DAG node per stage. (rev. 18 Oct) | JSON; h; units | None | Re-running a run record's inputs reproduces the output keys of all deterministic stages (100%); GPU stages within the R-EN-02 tolerance. | Runner → all phases |
| R-RR-02 | Shall | For every requirement tested in a run, the run record holds one result row with: requirement ID, metric, target, pass/fail/not-testable, sample size (count), and a 95% interval from a bootstrap resampled by game (1,000 resamples, initial value, to calibrate). A requirement passes only by the rule of R-VA-20 (the lower end of that interval at or above the target); the sample size and interval are those of held-out games, with the development value stored beside them. (rev. 18 Oct; 4 Dec) | metric unit; count | A requirement with no gold sample yet is reported "not testable", never "pass" | 100% of tested IDs have all six fields; an ID with no gold sample is "not testable", never "pass". | Gold sets → phase gates |
| R-RR-03 | Shall | R-RR-03a: Every Shall fail and Should miss has a failure analysis with error rate per slice: the 9 named technical slices plus 6 game-situation slices (transition vs half-court, after timeout, shot clock <= 5 s at the event, last 240 s of a half, media segment, camera shot type during the event) and a confusion matrix. (split 18 Oct) | %; count; label | None | 100% of failed IDs have both parts; every slice shows n; slices with n < 50 are listed, not flagged; a linter checks the cause value is in the fixed list (count of invalid causes = 0). | Run → planner, HR queue |
| R-RR-03b | Shall | The same file lists the 20 worst cases (frame index, clip link), one cause from the fixed list {data, label, model, threshold, upstream gate, compute} and the next fix with expected gain in metric points. (split 18 Oct) |  |  | 100% of failed IDs have both parts; every slice shows n; slices with n < 50 are listed, not flagged; a linter checks the cause value is in the fixed list (count of invalid causes = 0). |  |
| R-RR-04 | Shall | Slice report on passing runs too, with a "pass, weak slice" flag when any slice of n ≥ 50 is more than 5 points below target (proposal) | %; flag | Slices with n < 50 are shown, not flagged | Flag present when the condition holds on a seeded test case | Run → planner |
| R-RR-05 | Shall | Error catalogue: one append-only row per failed case across all runs, with gold label, prediction, slice values, model version | Parquet row | None | Row count equals failed cases summed over runs | Runs → HR active learning (failed cases are reviewed first) |
| R-RR-06 | Shall | Delta report against the previous run on the same gold set, per metric and per slice | metric points | First run of a metric: baseline only | Present on every run after the first | Runs → regression check |
| R-RR-07 | Shall | Targets are changed only by the planner, with a logged date, old value, new value and reason; the runner never edits a threshold to make a test pass | Log line | None | Diff of threshold files shows planner author only | Planner → governance |
| R-RR-08 | Shall | Failed-run outputs kept until the fix is verified; nothing deleted without Aldemir's explicit yes | Files | None | Audit of `results/` and Drive against the error catalogue | Runner → audit |
| R-RR-09 | Should | Weekly digest in `coord/BOARD.md`: tests passed, failed, top 3 causes, units spent | Text; units | Off-season: monthly | Digest exists for each week with runs | Runs → Aldemir |
| R-RR-10 | Should | Every stage writes structured JSON-lines logs (stage, game, chunk, counters, warnings); the run record aggregates them. (added 18 Oct; was N-RR-01) |  |  | Logs present for 100% of stages; a failed chunk is findable from the run record in one lookup. | Lands in: private logs/\<run\_id>/ |
| R-RR-11 | Shall | Every execution of a stage writes one run record: run id, stage, game, status (ok, failed, skipped\_cached), start, end, duration, cost (processor seconds, GPU seconds, external calls, money), code version, config hash, the commit and how many declared files are not at it, every input with its key, its kind, the partition or raw file it was read from and its row count, every output with its key, row count, bytes and hashes, and break counts. One file per run, written also when the run fails. A code version and a config hash each open to one stored document: the declared files with their hashes, the declared config values. | stage\_runs (one JSON file per run); one version document per code version and per config hash; units s, count, bytes, $ | A public copy of a run record holds counts only (the house style of the markets run record). A run from files that are in no commit is recorded as such (DD-LN-14). | Every stage execution of the prototype has a record with every field, the registration of a raw file, the diff and the change sets included. Every version id opens to parts that give the id again. A forced failure leaves a record with status failed. The sum of the durations is within run\_time\_tolerance\_share of the wall time of the first build. | 013 (splits R-EN-19) |

## Data proof and quality

No number enters a model until it has been checked against an independent source or a hard rule; data that fails waits in quarantine instead of being fixed silently.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DQ-01 | Shall | Every external field with a second source is cross-checked per game and written as one row per (game, field, source pair) to dq\_cross\_source with tolerance and result: final score and every official box counting stat per player and team (official box vs ESPN data from hoopR releases, reference use only, vs CBBD) exact; jersey numbers exact; officials exact after crosswalk; lines <= 0.5 points (R-MK-22a); each disagreement resolved (value chosen, reason logged) or flagged. (rev. 18 Oct) | disagreement table | Single-source fields are tagged "single source" | 100% of two-source fields of processed games checked; 0 disagreements left neither resolved nor flagged; tolerances read from config; disagreement rate per field per season reported (%). | All pulls → every layer |
| R-DQ-02 | Shall | Contracts are generated from schema/tables/\*.yaml (type, unit, range, nullable, enum, PK uniqueness, FK existence) and run on every write; ranges include positions inside the court + 2.0 m (\|x\| <= 9.62 m, -3.61 <= y <= 29.06 m, ball height 0-15 m; named-spot decision 10, 23 Oct), game clock 0-1200 s per half and 0-300 s per extra period, shot clock 0-30 s; physical limits are not restated here but read from the one config key physics.\* shared with R-IV-13, R-EN-03 and R-DT-08 (see conflict K01). (rev. 18 Oct) | contract file | None | every spec in schema/tables/ produces a contract (107 on 11 Nov 2026); CI fails on a spec without type, unit (or "none") and range; 0 writes bypass the checker; one seeded out-of-range row per rule is rejected (100%); a unit test fails if any check hard-codes a limit. | Schema → DQ-03 |
| R-DQ-03 | Shall | Quarantine store: rows failing a contract are kept there with the reason; nothing in quarantine reaches a model | rows | Aldemir may release a row with a logged reason | Training manifests contain no quarantined row IDs | DQ-02 → RR |
| R-DQ-04 | Shall | Lineage at two levels: partition-level manifest (input output-keys, code and config hashes) for every table; row-level source\_ref only for event and registry rows, not per-frame rows. (rev. 18 Oct) | lineage record | None | For any row, the manifest chain of a table that a snapshot binds resolves to raw pulls or the video hash in ≤ 5 hops (a change set or a stat correction may take one more; the row chain is bounded by the depth of the declared stage graph); per-frame tables carry no per-row lineage string. | EN-04 → audit |
| R-DQ-05 | Shall | Raw copy of every external pull (exact response, time, URL or endpoint) stored before parsing, because sources change past data | file; UTC time | Paid sources: stored privately under their terms | Any table can be rebuilt from raw copies alone | APIs → DQ-04 |
| R-DQ-06 | Shall | R-DQ-06a: Per game, sum of possession points = final score per team; FGA = FGM + missed FG per team and player. (split 18 Oct) | pass/fail | None | 100% of games pass or go to quarantine with the failing identity named. | PBP, events → SY, EV |
| R-DQ-06b | Shall | Team minutes = 200 + 25 per extra period. (split 18 Oct) |  |  | 100% of games pass or go to quarantine with the failing identity named. |  |
| R-DQ-06c | Shall | Every chance ends in exactly one terminal event from the config list {made FG (and-one closes after its free throw), last free throw made, defensive rebound (including team and dead-ball rebounds as the scorer records them), turnover, offensive rebound after ring contact (opens the next chance), shot-clock reset inside the possession (defensive foul or kicked ball, max(20, left)), held ball with arrow throw-in, period end}. (split 18 Oct) |  |  | 0 chances with zero or two terminal events per game. |  |
| R-DQ-07 | Shall | Completeness report per game: share of filled fields per table | % | None | Report exists per game; fields under 95% flagged (proposal) | All tables → RR |
| R-DQ-08 | Shall | For each key field (list in config, R-EN-06) the per-game distribution is reported as quantiles from game 1; the population stability index against the running baseline (10 quantile bins, initial value, to calibrate) gives a drift verdict only once >= 10 games of the same source tier exist; PSI > 0.25 (proposal) raises a drift flag. (rev. 18 Oct) | PSI | Games 1-10 build the baseline (quantiles only, K17) | Games 1-10: quantiles only (0 PSI verdicts); from game 11: a seeded shifted game raises the flag and an unchanged replay of a baseline game does not. | All tables → RR, HR |
| R-DQ-09 | Shall | Merged into R-DQ-16: Known-bias register with a correction or flag for each: listed heights run high vs measured heights; home scorekeepers credit more assists, blocks and steals; manual shot-location entry error; PBP substitution timing errors | register row | None | Every model feature using a biased field names its correction | Literature, own checks → PC, EV, PR |
| R-DQ-10 | Should | Independent re-derivation: 1% of computed metrics recomputed by a second implementation or session | % agreement | None | Agreement ≥ 99.5% (proposal) | Pipeline → audit |
| R-DQ-11 | Shall | Invariant breaks are counted per invariant per 1,000 live-play frames (and per 100 transitions) per game and pass, with alarm thresholds in config. (added 18 Oct; was N-DQ-01) |  |  | Rates in every run record; a rate above its threshold blocks the game from training (R-SB-04 style). | Lands in: run\_requirement\_results (metric = break\_rate) |
| R-DQ-12 | Shall | Game 1 (UConn) outputs are frozen as a regression fixture; any later run whose row counts change by > 1% or whose key metrics change beyond tolerance raises a review item. (added 18 Oct; was N-DQ-02) |  |  | Fixture exists after the first full run; regression check runs on every stage change. | Lands in: results/fixtures/401856571/ (counts and metrics only; rows stay private) |
| R-DQ-13 | Shall | Event-volume sanity: per game, CV event counts are compared with PBP-implied ranges (e.g. passes per half-court chance 1.5-6.0, dribbles per touch 0-15, screens per chance 0-4; proposals) and out-of-range games are flagged. (added 18 Oct; was N-DQ-03) |  |  | Ranges in config; flags in the run record for 100% of processed games. | Lands in: dq\_reports |
| R-DQ-14 | Shall | At game end, final score, team fouls per half, player fouls and timeouts in our state record are reconciled to the official record; each disagreement becomes a correction whose source is the official record. (added 18 Oct; was N-DQ-04) |  |  | After reconciliation the four counts equal the official record on 100% of processed games; every applied correction links to a scoreboard flag or review. | Lands in: games.official\_record\_reconciled |
| R-DQ-15 | Shall | Published-number gate: Every number that leaves the lab (pitch, staff sheet, any public output) passes an automated check: counting stats equal the official box (0 tolerance), derived stats recompute from the official box within display rounding, each number carries its definition ID, n and source, and the top 5 claims of each document are signed off by a reviewer. (added 18 Oct; was N-DQ-05) |  |  | 100% of published numbers pass; an audit of 50 random published numbers per month finds 0 unreconciled values. | Lands in: published\_numbers (doc\_id, number\_id, value, definition\_id, n, source, reconciled, reviewer) |
| R-DQ-16 | Shall | A known-bias register lists each known source bias (listed heights, home-crew assists, blocks and steals, shot-location entry, substitution timing) with affected field, direction, measured size, correction or flag and evidence, and every affected column references its register row. (added 18 Oct; was N-DQ-06) |  |  | Register has >= 5 rows; 100% of affected columns in schema/tables reference a row; register validated by the ontology check; every model feature using a biased field names its correction (from R-DQ-09). | Lands in: venues.crew\_assist\_gap; venues.crew\_block\_gap; venues.crew\_steal\_gap; shots.assist\_official\_vs\_video |
| R-DQ-17 | Should | Per venue, measure the home stat crew's assist, block and steal gap against video-derived events, with a 95% interval, and flag venues whose gap interval excludes 0. (added 18 Oct; was N-DQ-07) |  |  | Gap reported for every venue with >= 150 made FGs with a visible prior pass; video assist rule fixed before measuring; intervals by bootstrap over games. | Lands in: venues.crew\_assist\_gap; venues.crew\_block\_gap; venues.crew\_steal\_gap; shots.assist\_official\_vs\_video |

## Data sources and parameter catalog

Twenty-six college-basketball sources were checked on 18 Oct 2026; the free ones already cover play-by-play, shot locations, lineups, ratings and closing lines for every D-I game, and about $210 a year buys what is unique in the paid ones. Full catalog: `docs/research/data_sources_catalog.md` (repo) and `research/data_sources_catalog.md` (project).

| Source | Cost | Gives us | Research and ML use |
| --- | --- | --- | --- |
| CollegeBasketballData.com (CBBD) | Free key | PBP from 2005-06, substitutions and lineups from 2023-24, lines with openers, adjusted ratings, Elo, recruiting, transfers | Allowed, including model training; no redistribution |
| hoopR (ESPN and NCAA engines) | Free (MIT) | ESPN PBP and shot x, y from 2006; NCAA-engine possessions, lineup stints, RAPM from 2010; NCAA shots from 2019; officials; crosswalk of team names | Package MIT; underlying ESPN and NCAA terms still apply, so use the prebuilt releases |
| Bart Torvik | Free | Team and player season and game data 2008–2026, game predictions, point-in-time ratings (Time Machine) | No terms page; throttle requests |
| KenPom | Web $24.95/yr; API $145/yr | Ratings archive since 1999, four factors, height, continuity, bench minutes, point distribution, luck, FanMatch predictions, referee ratings | API terms allow academic study and model building; web scraping not allowed |
| EvanMiya | Free BPR; Basic $30/yr | Bayesian player impact (BPR), 2–5-man lineup ratings, CSV export | No automated access that harms the site; no redistribution |
| Haslametrics | Free | Garbage-time-filtered efficiency, momentum, consistency, shot proximity | "Can be used as desired", with a link |
| ESPN APIs and BPI | Free, undocumented | PBP with shot x, y, win probability per play, odds open and close, officials, BPI | Terms forbid automated collection: use through hoopR releases or by hand |
| The Prediction Tracker | Free | Many systems' game predictions since 2003-04 | No terms seen |
| Sports-Reference, Massey | Free web | Box scores, composite ranks | Terms forbid AI or ML use without permission: manual cross-checks only |
| Synergy, Sportradar, ShotQuality | Team, B2B, or closed | Play types; B2B feeds; shot quality | No individual access; Synergy only through MSU staff |
| NBA Combine | Free | Wingspan, reach, hands, agility, sprint, vertical | Private, non-commercial |
| 247Sports, On3 | Free web | Recruiting ranks, transfers, NIL values | No scraping; manual or via CBBD |
| SBRO, The Odds API, Kalshi, Polymarket | Free; Odds API paid | Lines 2007-08 to 2021-22; odds from 2020-11-16; exchange prices | See the odds section |

**Common core (in most sources):** adjusted offensive and defensive efficiency, net rating, tempo, four factors, shooting splits, strength of schedule, player usage and offensive rating, player rate stats, pre-game win probability, PBP, shot coordinates, lineups, betting lines, officials, recruiting ranks, NET, height and experience.

**Worth having because only one source has it:** KenPom continuity, effective height, luck, FanMatch archive, home-court and referee ratings; Torvik point-in-time ratings, PORPAGATU! and rim, mid and dunk splits; EvanMiya BPR and lineup ratings; Haslametrics momentum and consistency; hoopR possession table with transition and garbage-time flags; CBBD substitution events and Elo; Combine body measures; Kalshi prices.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DS-01 | Shall | Source register: every source with cost, access, seasons, granularity and its terms for research and ML use, re-checked each season | register row | None | Every ingested table names a register row | Catalog → RG-03, RG-08 |
| R-DS-02 | Shall | Sources whose terms forbid ML use or automated collection (Sports-Reference, Massey, ESPN direct, KenPom web, 247) are used only by hand for cross-checks, unless an allowed channel exists (KenPom API) or permission is obtained; hoopR ESPN-based releases are reference only until ESPN terms are checked (D10) | rule | Aldemir may decide otherwise; the decision is logged | No model input traces to a restricted source | DS-01 → RG |
| R-DS-03 | Shall | Free sources are ingested before any paid source, in the listed order (hoopR releases, Torvik, CBBD, hoopR NCAA engine, NET, BPI snapshots, line history, prediction markets, Haslametrics, Prediction Tracker, recruiting and transfers via CBBD, Combine); the first pull of each passes R-DQ-02. (rev. 18 Oct) | tables | None | Source register first-pull dates are in the listed order; 100% of first pulls pass R-DQ-02; 0 scripted paid pulls before the last free one; Aldemir's own logins to paid sites are allowed (decision 11, 23 Oct; R-DS-17). | Catalog → P0.5 |
| R-DS-04 | Shall | Merged into R-FD-06: Backtests use point-in-time ratings only (Torvik Time Machine or daily archive, KenPom archive), with snapshot date strictly before the game date; end-of-season ratings are never used. (rev. 18 Oct) | as-of date | None | 0 backtest rows with rating snapshot date >= game date. | Torvik, KenPom → FD-06, PR |
| R-DS-05 | Shall | One bitemporal crosswalk (valid\_from, valid\_to, recorded\_at) for games, teams, players, venues, officials and coaches across ESPN, CBBD (play, sub and lineup athlete IDs are CBBD IDs), NCAA engine, Torvik, KenPom and EvanMiya name strings. (rev. 18 Oct) | key map | None | 100% of PBP athlete IDs of in-scope games resolve to an ESPN athlete ID or a local x- ID; 0 many-to-one mappings within a validity period; transfers and name changes resolve to one player\_id; every mapping carries its known-at date (from R-FD-19). | hoopR crosswalk → FD-02 |
| R-DS-06 | Shall | Play-by-play track (P0p) built from CBBD and the hoopR NCAA engine (both allow this use), cross-checked with each other | rows | Seasons before 2010 from CBBD only | Possession counts agree within 2% per game between the two (proposal) | CBBD, hoopR → SY-06, SY-10, OS-05 |
| R-DS-07 | Should | Paid tier, for Aldemir to approve (he may also read paid sites under his own login, decision 11, 23 Oct): KenPom API ($145/yr), EvanMiya Basic ($30/yr), one month of The Odds API 100K ($59; paid odds history: "no budget", Aldemir, 4 Dec 2026; nothing is bought without his written yes) | $ | Nothing bought until approved | Approval logged | Catalog → DS-03 |
| R-DS-08 | Should | Excluded for now, still tracked (MSU staff did not respond, 11 Nov 2026). Synergy play types requested through MSU staff at the pitch | access | None | Request logged | P8 → ST validation |
| R-DS-09 | Should | Side study: the public rating systems compared on the same out-of-sample games (no peer-reviewed comparison exists; a possible paper) | log loss; RMSE | None | Pre-registered under HY rules | DS-03 → PR-03 |
| R-DS-16 | Shall | A source-definition register holds, per source field that encodes a definition, the source's own definition (paraphrased), URL, verified flag, check date, the columns carrying it and its difference from our definition. (added 18 Oct; was N-DS-01) |  |  | 100% of source-derived definitional columns link to a register row; every row re-checked each season (R-DS-01); seeded from source\_field\_map.md sections 4 and V with >= 15 rows. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-DS-17 | Shall | Data read from paid sites under Aldemir's own login (decision 11, 23 Oct) is stored privately, tagged with source and licence, never committed and never a model input until its use class (R-DS-10) is recorded; credentials are never stored. | tag | None | Every such table has source, licence and use-class tags before any model reads it. | Paid sources → DS-10 |

**Access check, 18 Oct (ESPN endpoint map, Sports-Reference, Massey, KenPom, EvanMiya)**

Only the KenPom API and Kaggle's Massey file explicitly allow model building; ESPN, Sports-Reference, the Massey site and EvanMiya restrict scripted collection or ML use. Full report: `docs/research/espn_sr_massey_access.md`.

| Source | What we found | How we may use it |
| --- | --- | --- |
| Public-ESPN-API (GitHub, MIT, active Sept 2026) | Documentation of ESPN's undocumented endpoints (412 v2 + 97 v3 routes) with reference code; 8 of about 10 spot checks matched on an MSU game; the date-range scoreboard example fails and the BPI list returns only 25 teams | Field and endpoint reference only; ESPN's terms still ban automated dataset building and AI/ML use, and the repo itself says reachable does not mean permitted |
| Sports-Reference | The AI/ML ban covers any copying or use of its content, however collected (copy-paste, CSV export, Stathead); bot limit 20 requests a minute; sportsipy is unmaintained since 2021 | Manual, cited cross-checks only, never model input, unless they grant permission in writing |
| Massey (site) | Terms bar reproduction and AI/ML use without written consent (wording read via excerpts; unverified) | Ask Massey in writing |
| Massey (Kaggle MMasseyOrdinals) | Many systems' rankings 2003 onward; competition rules allow any purpose including academic research (CC BY 4.0), but the file may not be redistributed | Internal use, cited, never republished |
| KenPom API | 11 team-level endpoints; $145/yr (no free tier found, so "free" needs checking on your account); terms allow research and model building with attribution, no public display | Primary ratings source |
| EvanMiya | Free tier: team and player ratings back to 2009; CSV export needs Basic ($30/yr); personal, non-commercial use | Manual reference; export only with Basic |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DS-10 | Shall | Each source is tagged with one use class: model input allowed, reference only, or blocked until permission, as listed in docs/research/data\_sources\_catalog.md; Kaggle Massey Ordinals are reference only until permission is granted (R-DS-12, D11) (Massey site terms forbid AI/ML training without consent). (rev. 18 Oct) | tag | Aldemir may override with a logged decision | 0 model features trace to a source not tagged "model input allowed". | DS-01 → RG-03 |
| R-DS-11 | Shall | KenPom API key stored as a secret outside the repo; every pull records endpoint, date and attribution; nothing from it is displayed publicly | log row | None | No key in the repo history; attribution on every report that uses it | KenPom → FD-06, PR |
| R-DS-12 | Should | Written permission requests to Sports-Reference and Massey for research model use, with replies stored | letter | None | Request and reply on file | Aldemir → DS-10 |

**Data already on Aldemir's Mac (found 18 Oct)**

| Where | What | Use and limits |
| --- | --- | --- |
| the private working folder (39 CSV files) | Kaggle March Madness compilation: tournament teams only (68 a year), 2008–2026; KenPom and Torvik team stats, EvanMiya, 538, TeamRankings, NET team sheets, AP polls, coach and seed results, and `Tournament Locations.csv` with campus and venue coordinates, time zones crossed and distance in km | End-of-season numbers: fine for tournament-game tests (H21, C60, C64 can start from the locations file), never as pre-game features for regular-season games (leakage). Dataset licence to be checked on its Kaggle page; underlying site terms still apply |
| the private working folder (reported by the Mac session) | EvanMiya exports for 2025-26: teams (365), players (3,152), five-man lineups (762), 2026 tournament simulation; MSU lineup Carr/Cooper/Fears/Kohler/Teng +53.3 over about 200 possessions | Personal, non-commercial use per EvanMiya's terms; useful as priors for player cards and lineups (R-CH-01); stored privately, never in the public repo |
| the private working folder: Roboflow notebooks (two) | "Basketball AI" pipelines: RF-DETR player, ball, number and referee detection; SAM2 tracking; team clustering; jersey-number reading; court keypoints and court mapping; jump-shot make or miss | The closest public reference for gates G1–G4 and G8; models are hosted by Roboflow (API key; model licences to log in the register) |
| the private working folder | Coaching document on help rotations | Reference for R-DF-02 and R-DF-15 |
| ESPN play-by-play pulled by the Job D agent (about 11,500 games, in a temporary folder outside the project) | Possessions and transition numbers for 2024-25 and 2025-26 | Kept by Aldemir's decision as a quarantined reference: copied to a private data folder, tagged "ESPN terms: reference only", never model input; rebuilt from CBBD and hoopR for modelling |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-RG-11 | Shall | The public-repo line is enforced in code: every row writer (video, processed, markets raw and parsed, review clips) uses one shared private-root guard; a pre-commit hook blocks .parquet, video and row-level CSV under the repo except whitelisted registry files. Markets RawStore already calls ensure\_private (fixed 2026-10-18, test\_engineer\_review\_fixes.py). (rev. 18 Oct) | rule | None | Writing under the repo raises in a unit test for every writer; committing a .parquet or a 1 MB CSV under results/ fails the hook. | RG-03 → governance |
| R-DS-13 | Shall | R-DS-13a: The CBBD key is stored only in the Mac keychain or a private .env outside the repo. (split 18 Oct) | requests per month | A paid tier ($1–$10 a month) only if the monthly plan exceeds the free quota | 0 key matches in repo history. | CBBD → DS-06, P0p |
| R-DS-13b | Shall | Every CBBD call is logged and cached; monthly calls stay <= 1,000 (free-tier quota shared with College Football Data); identical calls are served from cache. (split 18 Oct) |  |  | monthly calls <= 1,000 and 0 repeated identical calls. |  |
| R-DS-13c | Should | Bulk endpoints (by date or season) are used instead of per-game calls. (split 18 Oct) |  |  | share of calls that are per-game <= 10% (initial value, to calibrate). |  |
| R-DS-14 | Shall | The connected "KenPom API" tool is a Parse.bot scraper of kenpom.com, not KenPom's official API; KenPom's web terms forbid scrapers, so it is not used for project data. Official API ($145/yr) when approved | rule | Manual look-ups on kenpom.com stay fine | No project file traces to the scraper | DS-10 → RG |
| R-DS-15 | Shall | Research sessions may read bot-blocking sites (MGoBlog, Breakthrough Basketball, The Only Colors) through Aldemir's Chrome, read-only: no logins, no forms, no paywall bypass, tab closed afterwards (approved by Aldemir, 18 Oct) | rule | None | Each visit logged with URL and date | Aldemir → research jobs |

## The causal stack

Your chain, as the system will compute it: each layer is built only from the layers above it, and possession value is where they meet.

&#91;embedded content: causal stack · 7 layers, 2 side inputs\]

Defense is read from the same movements as offense; context enters when possessions are simulated into segments and games.

## Foundation data and metadata layer

Every game gets one row in a game registry before any video is touched, and every later file links back to that row. Nothing enters training without its registry row.

**Game registry: one row per game**

- ESPN game ID, date, local tip time, season, game type (exhibition, non-conference, Big Ten, Big Ten tournament, NCAA tournament) and round
- Home, away or neutral; venue, city, capacity, attendance
- Opponent, opponent conference, both head coaches
- TV network and broadcast crew
- The three referees (ESPN's game summary lists them)
- Final score, score by half, overtime
- MSU jersey color and opponent jersey color
- Footage source (YouTube, your B1G+ recording, other), file path, resolution, frame rate, length, footage quality score
- Play-by-play available, shot coordinates available
- Market data at close: spread, total, moneyline, first-half lines (source still to be found; ESPN's odds fields were empty for past games)
- Days of rest, travel distance and time zones crossed, for both teams
- Both teams' adjusted ratings (KenPom or Torvik) as of the day before the game
- Availability notes (your input)

**Roster registry: one row per player per season**

- ESPN player ID, name, jersey number (numbers can change between seasons), listed position, height, weight, class year, shooting hand, transfer origin
- Same registry for every opponent's roster

**Player attribute profile: one card per player, built before any game is extracted**

- Body: height (cm), weight (kg), wingspan (cm), standing reach (cm), hand length and width (cm), shoe size where published; flagged "not public" when missing, never guessed
- Laterality: shooting hand, dominant dribble hand, preferred finishing hand, preferred drive direction (measured from video)
- Athletic: sprint speed, acceleration, vertical estimate, measured from tracking; combine numbers where they exist (NBA Draft Combine publishes them for invitees)
- History: age, class, years in Izzo's system, previous school, recruiting ranking, position history, change in weight and height season to season
- Load and health: minutes per game, continuous-minutes pattern, games missed, public injury history (your availability log)
- Skill splits: free-throw rate and accuracy, shooting by distance and angle bin, usage, turnover rate, foul rate, offensive and defensive rebound rates
- Behaviour: shot-clock usage when he has the ball, pass-or-shoot tendency per zone, help frequency on defense
- Sources: ESPN roster, MSU roster page, Sports-Reference, recruiting sites, combine data, our own tracking; every field carries its source and date

**Team and coach profiles**

- Team: pace, four factors, shot profile by angle and distance, set frequency, scheme frequency on defense, rotation depth, continuity (returning minutes)
- Coach: years at the school, set library observed, timeout usage, substitution patterns, late-game choices, record by situation

**Availability log: one row per player per game**

- Status (played, out, limited, returned), minutes, source link, note
- I build the date list from the schedule; you fill or confirm the status

**Opponent baselines**

- Adjusted offensive and defensive efficiency, tempo, the four factors (shooting, turnovers, rebounding, free throws), 3-point attempt rate, all as of the game date, never end-of-season
- Play-type tendencies where we can derive them

**Rules for the whole layer**

- No leakage: a feature for a game uses only what was known before tip
- Every file is stamped with its source, pull date and code version
- One shared player and game ID system across video, play-by-play, market and context data

**Requirements (testable): foundation**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-FD-01 | Shall | One games-registry row per game, written before any video of it is processed, with every field of schema/tables/games.yaml. (rev. 18 Oct) | 1 row per game | Facts not yet public (future referees, closing line) marked "pending" with the date checked | 100% of games with footage have a row; 0 nulls in game\_id, date, site, opponent, both jersey colours, footage path, fps, resolution; row timestamp < first processing timestamp. | ESPN API → every layer |
| R-FD-02 | Shall | ESPN game ID is the game-level join key; within a game, rows join on (game\_id, source, source key) or on (video\_id, frame\_index); no join on names or times without the crosswalk or clock\_map. (rev. 18 Oct) | ID | None | Lint over transforms: 0 joins on team or player names; every game row has its CBBD game ID or a recorded "none". | Registry → every layer |
| R-FD-03 | Shall | Roster registry per player per season for MSU and every opponent with footage, with jersey-number history and the dates each number applied (without the status note "(today registry/rosters.csv has 29 rows, so this fails)"; move that note to the run record.) (rev. 18 Oct) | 1 row per player-season | Walk-ons missing from ESPN added by hand with source | 0 PBP players without a roster row; 0 number mismatches against the broadcast on 3 games. | ESPN, school rosters → identity |
| R-FD-04 | Shall | Merged into R-PC-14: Player attribute card; every field carries source and date | cm, kg, label | Unpublished fields say "not public"; never estimated | 0 fields without a source; 0 imputed body measures | Rosters, combine → identity, matchups |
| R-FD-05 | Shall | Availability log per player per game with status at tip (available, out, questionable or game-time decision, minutes restriction, suspended), the as-of UTC time and source of each status, reconciled after the game with 'did not play' from the box. (rev. 18 Oct) | status label; min | Status unknown after search → "unconfirmed" for Aldemir | Every rostered player has a status row per game with source and as-of ≤ tip; post-game reconciliation with the box on 100% of games. | Box score, news, Aldemir → context, prediction |
| R-FD-06 | Shall | For each game, opponent and team ratings (KenPom or Torvik) are taken from the latest snapshot dated on or before the day before tip (local date); a missing snapshot falls back to the nearest earlier one, flagged with its date. End-of-season ratings are never used, in features or backtests (Torvik Time Machine or daily archive, KenPom archive; from R-DS-04). (rev. 18 Oct) | rating points | Missing snapshot → nearest earlier one, flagged with its date | 0 rating rows dated on or after the tip date; every fallback row flagged with its snapshot date. | Ratings archives → prediction priors |
| R-FD-07 | Shall | Team and coach profiles computed only from games played before the target game | per-game tables | Season openers use the prior season, flagged | Recomputing a profile from a truncated game list gives identical values | Registry, events → context, scouting |
| R-FD-08 | Shall | Officials per game: the two or three on-court officials (Rule 2-1.1.a) with name, crew position (referee, umpire), crew-chief flag, source and as-of UTC; mid-game replacements logged with game clock; a missing name is "unknown", never guessed. (rev. 18 Oct) | 3 names | ESPN missing a name → "unknown", never guessed | 100% of processed games list 2 or 3 officials (3 expected in D-I) or a flagged unknown, cross-checked under R-DQ-01. | ESPN summary → RF, context |
| R-FD-09 | Shall | Video specs live in video\_files (one game, several files); the registry row lists video\_ids. (rev. 18 Oct) | hash; fps; px; s | None | Both first games: hash, fps (29.97, as ffprobe reports it: 27003/901), resolution, codec, duration, edit type present. | Drive → VI, audit |
| R-FD-10 | Shall | Registry versioned; every change logged with who, when, why | log line | None | Diff between versions explains every changed cell | All registries → audit |
| R-FD-11 | Should | Arena registry (one row per venue): venue ID, capacity, altitude (m), coordinates, floor template ID, main-camera side; R-VI-13 (camera registry) and R-CX-04 (venue context) read from it instead of restating fields. (rev. 18 Oct) | m; count | Neutral sites added when first seen | Every game links to an arena row; 0 venue fields stored twice. | Venues → calibration, context |
| R-FD-12 | Should | Program-history fields: years in Izzo's system, transfer origin, recruiting rank | years; rank | Unranked recruits marked "unranked" | 100% of MSU players filled or flagged | Recruiting sites → player cards |
| R-FD-13 | Shall | The games registry gains cbbd\_game\_id, video\_ids, scorebug\_left\_team\_id (team order on the bug), media\_format (16/12/8/4 or 15/10/5) and pbp\_status. (added 18 Oct; was N-FD-01) |  |  | Filled for both first games (Louisville CBBD ID resolved or "none"); scorebug order matches W3 (UConn file: MSU left; Louisville file: Louisville left). | Lands in: games / registry/games.csv |
| R-FD-14 | Shall | Each game stores the home bench end and the home team's first-half attacked basket in the full-court frame before tracking runs; tracking verifies both. (added 18 Oct; was N-FD-02) |  |  | Filled for 100% of processed games before tracking; bench-person detections fall on the declared end on >= 99% of main-camera frames where bench persons are visible; first-half basket agrees with the first made field goal on 100% of games. | Lands in: games.home\_bench\_end\_fc; games.home\_attacks\_first\_half\_fc; venues.home\_bench\_end\_default\_fc |
| R-FD-15 | Shall | Game registry status distinguishes forfeited, no-contest and suspended games, with the playing time completed (s) and the rule applied. (added 18 Oct; was N-FD-03) |  |  | games.status takes values final, forfeit, no\_contest, suspended, postponed, canceled; for every non-final game the completed playing time is stored in s (+/- 1 s) and the game is excluded from engine training unless status = final. | Lands in: games.status enum: add forfeit, no\_contest, suspended; new column games.playing\_time\_completed\_s (s). |
| R-FD-16 | Should | Record interruptions longer than 300 s (floor, lighting, clock failure, emergencies) with cause, game clock at interruption and resumption date-time. (added 18 Oct; was N-FD-04) |  |  | Each interruption row carries game\_clock\_s (0.1 s), period, cause from a fixed list and resumption UTC; possessions spanning an interruption are flagged and excluded from tempo statistics. | Lands in: New stoppage cause interruption in state\_frame.stoppage\_kind; new columns games.interrupted (bool), games.resumed\_utc. |
| R-FD-17 | Should | Source game-flow descriptors kept on the registry row (CBBD excitement; KenPom excitement/tension/dominance if the API is bought), post-game only. (added 18 Oct; was N-FD-05) |  |  | Stored with source and as-of = post-game; 0 pre-game features read them (leakage lint). | Lands in: games.excitement\_cbbd |
| R-FD-18 | Should | Each game row stores the game-ball manufacturer and model with its public source, or 'not\_public'. (added 18 Oct; was N-FD-06) |  |  | Filled (value or 'not\_public') for 100% of registered games; every non-'not\_public' value has a URL and checked date. | Lands in: games.ball\_model; games.ball\_model\_source |

**Requirements (testable): player cards in depth**

A card is frozen per game date, so a model only ever sees what was known before that tip.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PC-01 | Shall | Identity block: ESPN ID, name as broadcast says it, jersey-number history, listed position, age at tip (birth date not stored, D14), class and eligibility year | ID; years | Birth date not public: age from class, flagged | 100% of rostered players filled or flagged | Rosters → ID, cards |
| R-PC-02 | Shall | Origin block: hometown (city, state or country, coordinates), high school, prep school, AAU or club program, previous colleges in order | text; lat/long | None | Filled for every MSU player and every opponent starter | School bios, recruiting sites → PC-09, CX |
| R-PC-03 | Shall | Great-circle distance (km) from hometown coordinates to campus and to each venue, per player. (rev. 18 Oct) | km | None | Recomputed haversine distance equals the stored one within 1 km (initial value, to calibrate) on 100% of rows. | PC-02 → H21, CX travel |
| R-PC-04 | Shall | Body block: listed height and weight, measured height, wingspan, standing reach, hand length and width where published; wingspan minus height | cm; kg | Listed heights tagged "listed" and corrected per R-DQ-09; unpublished fields "not public" | No body value without source and the listed or measured tag | Rosters, combine → ID build cue, matchups |
| R-PC-05 | Shall | Athletic block per player from our tracking: top speed (m/s, 95th percentile of 1-s smoothed speed, not the single maximum), peak acceleration and deceleration (m/s², only where the propagated sigma passes the K03 gate), lateral slide speed (m/s), change-of-direction time (s), jump height (m, only after R-CG-11 passes +/- 0.05 m on 50 hand-measured jumps); each with n (efforts), games, covered minutes and a 95% interval; only stints with >= 70% on-camera time (K13) across >= 3 games; else "provisional" or empty. (rev. 18 Oct) | m/s; m/s²; s; m | Fewer than 3 games observed: "provisional" | 100% of values carry n and interval; top speed within the measured tracking speed error of a reference (radar or hand-timed sprint) on >= 20 efforts (tolerance from R-PL-13); empty when the gates fail. | DT-08, PL → matchups, PR |
| R-PC-06 | Shall | R-PC-06a: Shooting block per player: make rates by sector and ring, catch-and-shoot vs pull-up (R-EV-07 definitions), rim, mid-range, three, free throws; each a beta-binomial posterior with the prior fitted on the D-I population for that sector x ring x shot type, stored with n, posterior mean and 80% interval. (split 18 Oct) | % with interval | None | for 20 random player-zones the posterior recomputes from stored counts and prior parameters within 1e-6; 100% of rates carry prior and n. | EV-07, PBP → VL-04 |
| R-PC-06b | Should | (hypothesis, registered under R-HY) free-throw % improves the three-point prior. (split 18 Oct) |  |  | pre-registered test with log-loss change on held-out games. |  |
| R-PC-07 | Shall | Playmaking block per player: assist rate, potential assists (R-EV-03 definition), hockey assists, turnover rate by type, and three measured pass fields replacing "pass difficulty": pass distance (m), lane openness (m, nearest defender to the pass line) and receiver nearest-defender distance at the catch (m); each with n. (rev. 18 Oct) | rates | None | Recomputation equals stored values (0 differences); assist and turnover rates from official PBP within 0.5 percentage points of the box (initial value, to calibrate); the three pass fields filled on >= 90% of passes with both players mapped; 0 free-text "difficulty" columns. | EV-02, EV-03 → VL |
| R-PC-08 | Shall | Rebounding and defense: offensive and defensive rebound rates, box-out rate, matchup points allowed, steal, block and foul rates (matchup points allowed only for matchups with >= 30 possessions.) (rev. 18 Oct) | rates; points per 100 | Matchups with < 30 possessions: descriptive only | Recomputation equals stored values; rebound, steal, block and foul rates agree with box-score-derived rates within 0.5 pp (initial value, to calibrate). | EV-08, DF-01 → VL-07 |
| R-PC-09 | Shall | Prior-level physicality: foul rate, free-throw rate allowed and offensive-rebound rate of the player's previous school and conference, as a measured stand-in for "how physical" his background was (rev. 18 Oct) | rates | First-year players: high-school level unknown, flagged | Recomputed from prior-level PBP equals stored values; source season and team recorded on 100% of values. | SY-06 → matchups, OS |
| R-PC-10 | Shall | Role clusters are soft memberships fitted on the D-I population where PBP features allow, with bootstrap stability (adjusted Rand index ≥ 0.80 over 200 game-level resamples); unstable clusters are not shown. (rev. 18 Oct) | %; count; s; cluster | None | stability reported per cluster per season. | EV, BL → CH, PR |
| R-PC-11 | Shall | Every tendency (drive direction, finishing hand, shot-clock use, pass-or-shoot by zone, help frequency) stores n, as-of date and a shrunk estimate; the display hides a tendency below its reliability n (n70 from the reliability study R-VA-13) and, until that study exists, below n = 30 events. (rev. 18 Oct) | % | n < 30 per cell: descriptive | 100% of tendency rows carry n, as\_of and shrunk value; the display layer shows 0 tendencies below the threshold. | EV, DF → OS, matchups |
| R-PC-12 | Shall | Development block: season-over-season and within-season change per stat (units per season) with a 95% interval, and career D-I minutes (min). (rev. 18 Oct) | change per season; min | None | 100% of trend values carry an interval; career minutes equal the sum of box-score minutes (0 min difference). | PBP → PR priors |
| R-PC-13 | Shall | Recruiting and outside rankings: composite rank and stars, draft-board rank where public | rank | Unranked: "unranked" | Source and date per value | Recruiting sites → priors |
| R-PC-14 | Shall | Card frozen per game date (snapshot), with source and date on every field; unpublished fields say "not public" and are never estimated (0 imputed body measures; from R-FD-04) | snapshot | None | Leakage test: no field dated after tip | All above → PR |
| R-PC-15 | Shall | Excluded by design, never collected, stored, derived or used as a feature, whatever the source says: face data (images, crops, embeddings, keypoints); skin colour or tone; hair type, hairstyle, hair colour and facial hair; race, ethnicity or proxies for them (such as hometown demographic make-up); tattoos; private health; protective equipment (tape, braces, wraps, sleeves, pads, masks); date of birth (age at tip only, D14); private social media. A source sentence that mixes an allowed fact with an excluded one is stored only as the allowed part | rule | None | Card schema audit finds none of these fields | RG → governance |
| R-PC-16 | Should | International and pro background per player (FIBA youth events, pro leagues, games played), with source and date. (rev. 18 Oct) | text; games | None | For MSU players, 100% of fields filled or marked "not public" after a documented search. | Bios → cards |
| R-PC-17 | Should | Store shooting hand (L/R) per player from release pose with the number of clear releases seen, and use it as an identity tie-breaker (R-ID-13). (added 18 Oct; was N-PC-01) |  |  | Value only with n >= 10 clear releases; agrees with film labels for 100% of MSU players with n >= 10. | Lands in: players.shooting\_hand, shooting\_hand\_n |
| R-PC-18 | Shall | Every player-card metric displays n, reliability (R-VA-13), posterior interval and a D-I population percentile when a population source exists; metrics with only MSU-game data are labelled "MSU games only". (added 18 Oct; was N-PC-02) |  |  | Fields present on 100% of displayed card metrics. | Lands in: profile\_snapshots |
| R-PC-19 | Should | Store roster status per player-season (scholarship, walk-on, preferred walk-on, manager-turned-player, unknown) with source. (added 18 Oct; was N-PC-03) |  |  | Filled or "unknown" for 100% of MSU players; every non-unknown value has a source and date. | Lands in: players.roster\_status (dictionary\_players.md) |
| R-PC-20 | Should | Store shoe size (US men's) where published, for a CV foot-size scale check. (added 18 Oct; was N-PC-04) |  |  | Field present; filled or "not public" (expected \~0% public). | Lands in: players.shoe\_size\_us (dictionary\_players.md) |
| R-PC-21 | Should | Rosters store each player's season captain designation with source, and player-game context the game captain where visible. (added 18 Oct; was N-PC-05) |  |  | Filled ('unknown' allowed) for 100% of rostered players; every 'season\_captain' has a source URL. | Lands in: rosters.captain; rosters.captain\_source; player\_game\_context.game\_captain |
| R-PC-22 | Should | NIL values on player cards carry source URL, publication date and kind (estimate/reported) and are never a model input (D24, 19 Oct). (added 18 Oct; was N-PC-06) |  |  | 100% of non-null NIL values have all three fields; feature-registry test shows 0 model inputs using NIL without a registered hypothesis ID. | Lands in: player\_card\_template.nil\_source; player\_card\_template.nil\_as\_of\_date; player\_card\_template.nil\_kind |
| R-PC-23 | Shall | Baseline spot shooting map, built now from play-by-play shot coordinates (no video needed): for every MSU player and every opponent player, attempts, makes and the shrunk make rate (R-PC-06a posterior, 80% interval) at each named spot (rim, short corner, block, elbow, nail, left and right corner three, wing three, slot three, top three, mid-range by side) and by sector x ring, against the D-I average for that spot. Covers all seasons with coordinates (2019-20 onward), including a transfer's games at his previous school. Each map states its location coverage (share of the player's shots that have coordinates). Video later adds context splits (catch-and-shoot, pull-up, contested, shot clock) without changing the spot definitions. (added 19 Oct, Aldemir) | count, probability 0-1 | Shots without coordinates: counted in zone totals by shot type only, never placed on a spot; cells below the R-PC-11 display n are shown grey with the interval. | Coordinate conversion checked: rims land at the two rim centres within 0.3 m on 100 sampled shots; on the two pilot games the play-by-play spot agrees with the video spot on ≥ 90% of shots (M-SQ-008); location coverage reported per player and season; posterior intervals cover the held-out make rate at the stated level (calibration check on the 2025-26 season). | Lands in: player\_spot\_shooting (proposed); uses M-SQ-001, M-SQ-004, M-SQ-046, M-SHOOT-021. Feeds: player cards, engine L2 shot model, scouting, R-PC-24. |
| R-PC-24 | Should | Spot game plan per opponent: for each opponent player, his best and worst spots (posterior vs D-I average) and his share of shots there; for each MSU defender, opponents' make rate by spot when he is the nearest defender at release (video era). Shown as the spots to take away and the spots to allow. (added 19 Oct) | probability 0-1, % | Defender split needs tracking; before video only the shooter side exists. | Generated for every opponent before tip from data with tip < cutoff (R-VA-12); after the game, the opponent's shots by spot are compared with the plan. | Lands in: opponent\_spot\_plan (proposed). Feeds: scouting, pitch. |
| R-PC-25 | Shall | Player profiles. One profile per player and season, with a closed list of fields (39 in six groups: identity, listed facts, body as published, kit per game, shooting as counted, video slots). Every field has a definition, a unit, a source class, a check and a privacy class. Every published value is stored with its value, unit, source class, source reference, source date, read date, the exact wording of the source (one sentence) and a grade: official, official reported by an outlet, school stated, player stated, reported with the measurer named, or reported with the measurer not named (lowest, kept and marked). Accepted sources: the held feed and roster records, the public registry, the official roster page, an official measurement, a school release, a statement by the player, a named outlet, our own video layers, and values derived from these. Not accepted: forum posts, fan wikis, uncited aggregators, a model's guess, an estimate by eye. A field nobody published stays empty and is never guessed (R-PC-14). A value we measure from video is stored beside the published value, never over it. Where two sources disagree both are stored; the value of record is the official roster for listed facts and the official measurement for body measures. Kit per game is the appearance card of R-ID-12, read from video inside the shoe and torso polygons only. Profiles are private; the repo holds the schema, the code, tests on made-up players and counts. The exclusions of R-PC-15 are refused by the builder and the loader at any depth. (Aldemir, 4 Dec 2026) | field; unit per field | Opponents carry the counted shooting profile only, keyed by the provider id. Shoe size, shooting hand, hand length and hand width are empty until a source states them (0 of 21 Michigan State players published on 4 Dec). | 0 stored values without source, date and wording; the builder refuses a profile key or stored wording that holds an excluded token (tests/profiles/test\_privacy.py); 0 names, ids, rows or quoted sentences about a player in the repo; coverage counts per field and group are published without names (results/profiles). | Aldemir 4 Dec 2026 → R-PC-04, R-PC-14, R-PC-17, R-PC-20, models, fingerprint |
| R-PC-26 | Shall | Shooting profile, counted. Per player and season, from the held play-by-play: attempts and makes by value (2, 3, free throw), by court region (the 18 regions of the named-spots pack), by level-1 shot type (R-EV-32), by the feed's finer word where the game has the long text form, assisted or not, and the stated distance. Video slots stay empty until the video layers measure them: release height, release point offset, shooting pocket, set-point height, base width and stagger, release time and the level-2 shot mix, in the units of the measurement lab (stature; torso lengths; seconds). A profile is a prior for the models and the reference of the movement fingerprint. A profile used as a prior by a model that is scored on held-out games is built without those games (R-VA-20). | count; m over stature; s | A shot row with no shooter id is credited to nobody. A shot with no court location is counted by value and type, not placed in a region (95.7% of held attempts are located). | Tier 99: for the Michigan State players with an official player box, counted attempts, makes, threes and free throws equal the box for every player over the 35 games of 2025-26 (14 of 14 on 4 Dec); every located shot falls in exactly one region, equal to the reference evaluator; two builds give the same files. | docs/build/STREAM\_G.md → R-PC-06a, R-PC-23, R-EV-32, R-FP-01 |

## Global metadata on every record

Every frame, event, set instance and prediction is stamped with the same global fields, so any number can be filtered or joined by game state.

| Field | Unit or format |
| --- | --- |
| Game ID, season, game type | ESPN ID; text |
| Video frame index and timestamp | integer; ms from video start |
| Period and game clock | integer; s remaining, 0.1 s resolution |
| Shot clock | s remaining, 0.1 s resolution |
| Score MSU, score opponent, margin | points |
| Possession ID, chance ID, chance number | integers |
| Team in possession, basket attacked | MSU or opponent; north or south end of the court model |
| 10 player IDs on the floor | roster IDs |
| Team fouls, bonus status, personal fouls per player | counts |
| Timeouts left per team | counts |
| Scheme state of the defense | label + confidence |
| Camera shot type, coverage score | label; 0 to 1 |
| Court constants | court 28.65 m × 15.24 m; all positions in m |
| Model and code version | version string |
| Source and confidence for every value | source tag; 0 to 1 |

**Ball-control state (every frame)**

| State | Meaning |
| --- | --- |
| MSU ball | An MSU player holds or dribbles the ball in live play |
| Team X ball | An opponent player holds or dribbles the ball in live play |
| Contested | Live ball nobody controls: scramble, loose ball, tip, deflection, held-ball tie-up |
| In flight | Live ball in the air after a shot or pass, before anyone controls it |
| Inbound pending | Dead ball awaiting a throw-in; carries side (sideline or baseline), court half and the inbounding team |
| Dead | Whistle, free throws, timeout, end of period, review |

- Every state change is timestamped; possession and chance IDs follow from these changes
- Contested and in-flight time is counted separately, never credited to either team

**Vocabulary map: common terms ↔ our measured definitions**

- When a common term and the math disagree, both are kept and linked, so we can read coaches, commentators and articles correctly
- Example: coaches and broadcasts may call a spot "45"; our measurement puts the elbow at about 66° and the wing centre at 45°. The map records which spot a source means in that context; it does not rewrite every "45" we read
- Each entry: common term, measured definition (distance, angle, time), where the term is used, examples, and notes on ambiguity
- First entries: elbow, wing, slot, corner, short corner, dunker spot, block, top, nail, strong side, weak side, "two-side", "one-pass away", "help side", "tag", "low man"

**Requirements (testable): global metadata**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-MD-01 | Shall | Every stored row carries the key stamp: `game_id`, `pass`, `state_version` (or the stage output key), and either (`video_id`, `frame_index`) or (`period`, `game_clock_s`, `order_index`). The state stamp (all other fields of `schema/global_metadata.yaml`: clocks, score, fouls and bonus, timeouts, possession and chance, ball control, lineup, flow state) is obtained by an as-of join to `state_segments` and `clock_map`. It is materialised only in derived tables (`state_frame`, `state_second`) and in exports, which are regenerated, never edited. Fields that cannot exist hold an explicit value ("off"), never null. (rev. 18 Oct) | per record | Fields that cannot exist (shot clock during free throws) hold an explicit "off" value, never null | for a random 1% sample of rows of every table, the joined state equals the materialised `state_frame` / `state_second` of the same `state_version` (100%); no stored table other than `state_segments`, `clock_map` and `state_transitions` holds a copy of a state field (schema check); regenerating `state_frame` twice from the same inputs gives byte-identical Parquet. | Schema → every layer |
| R-MD-02 | Shall | Ball-control state per frame, one of the 6 states (naming the six states (home\_ball, away\_ball, contested, in flight, inbound pending, dead) and the vocabulary file.) (rev. 18 Oct) | label per frame | Non-main-camera frames: the state is "inferred" only while the scorebug clocks vouch for it, otherwise carried for 5 s, then "unknown" | >= 95% frames correct and >= 90% of state changes within ±0.2 s of gold-v1 (proposal). | Tracking, ball, PBP → possessions, transition, value |
| R-MD-03 | Shall | Inbound pending carries side (sideline or baseline), court half (front or back) and inbounding team | labels | None | ≥ 95% correct on gold-v1 (proposal) | Tracking, referee position → OOB sets |
| R-MD-04 | Shall | Possession and chance IDs derived from control changes; a possession ends only when the other team gains control | integer IDs | End of period closes the possession | Possessions per game within ±2 of the PBP-derived count; chance numbers match PBP offensive rebounds on 100% of logged ones (proposal) | MD-02, PBP → value, H3 |
| R-MD-05 | Shall | Live-play time split into MSU, opponent, contested, in flight, inbound pending, dead | s | None | The six totals sum to the video's live-play time within 1 s per game | MD-02 → pace, transition |
| R-MD-06 | Shall | Shot-clock start value per chance, following NCAA Rule 2-11.6 exactly (2026-27 rulebook): 30 s on a change of team control; 20 s flat when the offense first gains control in its frontcourt after a miss that hits the ring, whatever time was left (2-11.6.d.1); 20 s or the time remaining, whichever is greater, after a defensive foul or kicked ball with a frontcourt throw-in (2-11.6.c); clock off when the game clock shows less than a shot-clock period, but back on at 20 s in the 2-11.6.d cases (2-11.8). Corrected 18 Oct: the earlier "only if under 20 s" wording was wrong | s | Fouls and kicked balls follow their own reset rules; each rule cited from the rulebook in config | Value equals the scoreboard reading at chance start in ≥ 98% of chances (proposal) | Scoreboard OCR → chances, H3 |
| R-MD-07 | Shall | Merged into R-SR-03a: Team fouls per half and bonus state (bonus at the 7th team foul, double bonus at the 10th; counts reset only at the start of the second half; extra periods continue the second-half count, Rule 5-9.4), and timeouts left per team. (rev. 18 Oct) | counts; label | Overtime counts follow the rulebook entry in config | Equal to PBP-derived values at 100% of fouls and timeouts. | PBP → context, value of fouls |
| R-MD-08 | Shall | The video <-> game clock <-> shot clock <-> UTC map is stored as piecewise segments in a clock\_map table, one per running-clock stretch per video file and pass (video\_id, start/end frame, start/end video\_ts\_ms, period, game clock at both ends, rate, shot clock at start and status, UTC estimate with source and error, residuals); monotonic inside each running-clock stretch; UTC from PBP wall clock only where it is monotone over >= 3 consecutive plays, elsewhere interpolated with a stated error. (rev. 18 Oct) | ms ↔ s | Clock stopped: many frames map to one clock value | Over live main-camera frames with a legible clock: median \|OCR - map\| <= 0.1 s and 99th percentile <= 0.5 s; 100% of live frames in exactly one segment; game clock non-increasing within a segment (0 exceptions); non-monotone wall-clock stretches flagged with an error bound (s) per segment. | Scoreboard OCR → sync |
| R-MD-09 | Shall | Model version, source and confidence on every value | string; 0–1 | Official data (PBP) carries confidence 1 and its source | 100% of values carry all three | Pipeline → audit, HR |
| R-MD-10 | Shall | Vocabulary map: each term with measured definition, where used, examples, ambiguity notes | entries | Spatial terms are defined in config/named\_spots.yaml (short\_corner and one\_pass\_away since 0.3.3); capture radii and band edges are settled on film (docs/data/named\_spots.md section 12) | Every term used in templates and taxonomies resolves to an entry | Coaching sources → sets, defense, reading text |
| R-MD-11 | Should | Merged into R-VI-03 (18 Oct): Camera shot type and coverage score per frame (see video ingest) | label; 0–1 | None | See R-VI rows | Shot classifier → every layer's filters |
| R-MD-21 | Shall | Game state is stored once, as half-open validity intervals \[from, to) per (game, pass, dimension, state\_version) in state\_segments (value, src, conf, dq, opened\_by\_transition\_id; keyed by frame for video passes and by game clock for pbp\_only), plus clock\_map for the piecewise-linear game and shot clocks. Within a (game, pass, dimension, version), segments neither overlap nor leave gaps over the covered range. Per-frame (state\_frame) and per-second (state\_second) state are derived by an as-of join and regenerated deterministically after any change. Each corrected segment carries the correction's provenance. (added 18 Oct; was N-MD-01) |  |  | the view equals the reference per-frame build on 100% of frames and columns of games 1-2 (benchmark: 0 of 155,000 × 103 differ on 3 synthetic seeds); 0 gaps and 0 overlaps per dimension; a correction rebuilds only the segments of the affected dimensions inside its window, and the regenerated state\_frame equals a full rebuild (0 differing rows). | Lands in: new table state\_segments (game\_id, pass, dimension, value, valid\_from\_ts\_ms, valid\_to\_ts\_ms, valid\_from\_gc, valid\_to\_gc, period, source, conf, dq, opened\_by\_transition\_id) |
| R-MD-22 | Shall | Merged into R-MD-35: All stored state is team-neutral (by team\_id, or home/away): score, team fouls, bonus, timeouts by length, challenge, team in possession and arrow. MSU-relative fields (\*\_msu, \*\_opp, team\_in\_possession ∈ {msu, opponent}) exist only in derived tables and exports, mapped from games (MSU's team\_id). (added 18 Oct; was N-MD-02) |  |  | a pbp\_only non-MSU D-I game runs end to end with 0 nulls in team-relative state; for MSU games the derived MSU-relative fields equal the team-neutral ones under the mapping on 100% of frames. | Lands in: global\_metadata.yaml (score\_team\_a/b by team\_id), views \*\_msu |
| R-MD-23 | Shall | Every event row carries four time stamps: video\_ts\_ms (null for pbp\_only), period + game\_clock\_s, shot\_clock\_s with status, est\_utc with est\_utc\_err\_s. (added 18 Oct; was N-MD-03) |  |  | ≥ 99% of video-pass events have all four (UTC may carry a large error); 100% have period and game clock; >= 95% of PBP events of games with PBP wall clock carry est\_utc from clock\_map with err <= 30 s (from R-MD-18). | Lands in: all event tables |
| R-MD-24 | Shall | Rows that can be revised (PBP, OCR, reviews, crosswalk) carry known\_at\_utc (when the value was first available) in addition to the instant they describe; the view from the catalogue exposes record time (pbp\_versions.known\_at\_utc, current\_pointers.known\_from\_utc), content partitions hold no time. (added 18 Oct; was N-MD-04) |  |  | Leakage test: a feature at in-game instant t or pre-game cutoff C uses only rows with known\_at\_utc ≤ the matching UTC; 0 violations on games 1-2. | Lands in: provenance block |
| R-MD-25 | Should | Merged into R-MD-17: Score state carries times tied and each team's largest lead as of each second, with lead changes counted only when the leader differs from the last leader. (added 18 Oct; was N-MD-05) |  |  | End-of-game values equal ESPN leadChanges and team\_box.largest\_lead on 100% of games where published (differences logged with the source's definition). | Lands in: state\_second.times\_tied; state\_second.largest\_lead\_msu; state\_second.largest\_lead\_opp |
| R-MD-26 | Shall | Store per frame the team in control's frontcourt status, the frame it was established and the clause that established it (ball-floor contact, ball-player contact, dribbler both feet and ball, holder both feet, inherited in the air), with a 'uncertain' state when the deciding foot or ball point is within 0.10 m of the division-line edge. (added 18 Oct; was N-MD-06) |  |  | Status-change time within +/- 0.20 s of gold on >= 95% of 200 labelled backcourt-to-frontcourt crossings (proposal); 'uncertain' <= 5% of crossing frames; every PBP backcourt or 10-second violation shows a status sequence consistent with it (frontcourt -> backcourt, or backcourt for >= 10.0 s of the count). | Lands in: state\_frame.frontcourt\_status; state\_frame.frontcourt\_established\_ts\_ms; state\_frame.frontcourt\_basis; possessions.frontcourt\_entry\_s |
| R-MD-27 | Shall | Short corner, one pass away, help position and tag are defined in metres and degrees (values above) in the vocabulary map, and the named-spot dictionary returns short\_corner; help\_position and the screen tag are stored per frame, second or screen; passes\_away comes later from a learned passing-lane model (named-spot decision 12, 23 Oct). (added 18 Oct; was N-MD-07) |  |  | 0 vocabulary entries say 'to be defined'; spot() unit tests on 20 hand-placed points pass; passes\_away agrees with coach labels on >= 85% of 300 player-frames and tag with labels on >= 80% of 100 ball screens (proposal). | Lands in: player\_positions.passes\_away; defensive\_matchups.help\_position; screens.tag\_defender\_id; screens.tag\_contact\_s |
| R-MD-28 | Should | Every second carries game-clock seconds since each team's last made field goal and last point (in \*\_home / \*\_away columns, not named for one programme), carried across period breaks. (added 18 Oct; was N-MD-08) |  |  | Recomputes from score\_events within 0.1 s; values carried across half time are flagged; drought counts (>= 240 s) per game reported. | Lands in: state\_second.secs\_since\_fg\_home; state\_second.secs\_since\_fg\_away; state\_second.secs\_since\_point\_home; state\_second.secs\_since\_point\_away |
| R-MD-29 | Should | Each lineup stint stores composition descriptors for its five players (mean, max and min listed height in cm, height difference to the opponent unit, listed-position counts, bigs, shooters and ball handlers as of the game date, mean class year, archetype). (added 18 Oct; was N-MD-09) |  |  | Filled on 100% of stints with five known players; recomputes from rosters and as-of snapshots; leakage test shows 0 post-tip inputs. | Lands in: lineup\_stints.mean\_height\_cm; lineup\_stints.max\_height\_cm; lineup\_stints.min\_height\_cm; lineup\_stints.height\_diff\_cm; lineup\_stints.n\_listed\_g; lineup\_stints.n\_listed\_f; lineup\_stints.n\_listed\_c; lineup\_stints.n\_bigs; lineup\_stints.n\_shooters\_asof; lineup\_stints.n\_ball\_handlers\_asof; lineup\_stints.mean\_class\_year; lineup\_stints.archetype |
| R-MD-30 | Should | Each possession stores garbage-time flags side by side under three named definitions: the source flag (hoopR NCAA is\_garbage\_time and others), the CTG-adapted margin/time/starters rule (last 12:00 of the second half), and the win-probability rule (pre-possession WP > 0.98 or < 0.02 with <= 300 s left); no row is ever dropped by any of them; the win-probability rule is the primary flag and the other two are views (K28). (added 18 Oct; was N-MD-10) |  |  | All three flags present (or null with reason) on 100% of possessions; 0 rows dropped; share of possessions flagged per definition per game reported (%). | Lands in: possessions.is\_garbage\_time\_source, garbage\_time\_ctg\_adapted, garbage\_time\_wp |
| R-MD-31 | Shall | Broadcast vocabulary layer: Every analytic label shown to people has, in config/vocabulary\_map.yaml, a coach term, a broadcast phrase of ≤ 4 words (e.g. ICE → "forcing him baseline"), and a list of banned or ambiguous synonyms. (added 18 Oct; was N-MD-11) |  |  | 100% of labels used in outputs have all three; a coach or analyst review of 50 phrases rates ≥ 90% "acceptable on air". | Lands in: config/vocabulary\_map.yaml fields coach\_term, broadcast\_phrase, avoid |
| R-MD-32 | Shall | Decision-point snapshots: at each decision point of §1.4 (secure, inbound release, first frontcourt catch, screen moment, catch, drive start, post entry, release, rim contact, dead ball), store the 10 positions with σ, ball, both clocks, score, fouls, timeouts, lineups and the coverage score. (added 18 Oct; was N-MD-12) |  |  | Snapshot count per possession recomputes from events; ≥ 95% of decision points have a row. | Lands in: configuration\_snapshots (extend with decision\_point\_type) |
| R-MD-33 | Shall | Store a game-closeness record per game and per possession: max absolute margin over the game, seconds spent with margin ≤ 3 / ≤ 5 / ≤ 6 points, lead changes, ties, and a close-game class (max absolute margin ≤ 6 points after the first 300 s, initial value to calibrate); every possession carries a leverage weight (change in win probability between a score and a stop) so each basket in a close game is weighted more. (added 18 Oct; was N-MD-13) |  |  | All 4 fields present for 100% of games; leverage weights sum-check: mean leverage of possessions in close-class games > that of other games on the season set. |  |

**Requirements (testable): global metadata, added 18 Oct**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-MD-12 | Shall | Possession-arrow direction per frame | team | Before the opening tip: none | Equal to PBP at every held ball | PBP, EV-14 → value of held balls |
| R-MD-13 | Shall | R-MD-13a: 5-min window ID, a last-240-s flag (named late\_240, used for the under-4 media segment and late-game slices) and the single clutch flag from config (<= 300 s left in the second half or any extra period and margin <= 5 points) per record. (split 18 Oct) | labels | Overtime: own segment | recomputation from the clock equals stored values (0 differences). | MD-01 → PR windows, CO pressure |
| R-MD-13b | Shall | Media-timeout segment ID following Rule 5-14.10 and the game's media format (16/12/8/4 or 15/10/5 marks; a team timeout, review or challenge within 30 s before a mark becomes the media timeout, 5-14.10.e; first second-half team timeout takes media length, 5-14.10.d); boundaries from the observed media timeouts, not from the marks. (split 18 Oct) |  |  | media timeout times agree between video, scorebug and PBP on 100% of pilot games and segment boundaries match PBP media timeouts in >= 95% of segments (initial value, to calibrate). |  |
| R-MD-14 | Shall | Game context stamp on every record: game type, conference or non-conference, tournament and round, seeds, neutral site, home or away, campus-to-venue distance for both teams | labels; km | None | Equal to the registry and pre-game card | FD-01, CX-18 → every layer |
| R-MD-15 | Shall | Lineup IDs for both teams (the five players as one key) and minutes together so far this season | key; min | None | Recomputes from SY-03 | SY-03 → CH-01 |
| R-MD-16 | Shall | Merged into R-SR-20: Per player per record: personal fouls so far and a foul-trouble label from a config table of (fouls, period, seconds) cut-offs; default (Aldemir, K10): 2 fouls with first-half elapsed <= 900 s; 3 fouls with > 600 s left in the second half; 4 fouls with <= 600 s left in the second half or in overtime; the 2/4 rule kept as a named view (see N-SR-05). (rev. 18 Oct) | count; label | None | Counts equal PBP at 100% of fouls; labels recompute from the config table (0 differences); on-screen foul graphics read as weak labels (N-VI-05) agree on >= 95% of graphics read. | RF-03 → VL-10, CC-03 |
| R-MD-17 | Shall | Score state per second: margin, lead changes (counted only when the leader differs from the last leader), times tied, largest lead per team, stored in \*\_home / \*\_away columns (from R-MD-25); runs stored under three named config definitions, never merged: (a) unanswered points since the opponent's last point; (b) broadcast run "a-b" = the window ending now and starting right after a score by either team that maximises the running team's net points, displayed only when net >= the config threshold (default 8, K05); (c) register run = net >= 8 points in a rolling 120 s of game clock (beliefs register B1/B2), the primary definition for hypotheses; plus pre-possession win probability from a model trained only on data dated before the game (as-of), with model version. (rev. 18 Oct) | points; count; probability | Win probability empty before P6 | All three recompute from score\_events within 0 points; (b) matches on-screen run graphics on >= 90% of graphics read (weak label); the leakage test (R-VA-12) passes for the WP column. | EV-13, PR → CO, CC |
| R-MD-18 | Shall | Merged into R-MD-23: Event rows carry est\_utc and est\_utc\_err\_s (from clock\_map), not only game-level UTC. (rev. 18 Oct) | time; days | None | ≥ 95% of PBP events of games with PBP wall clock carry est\_utc with err ≤ 30 s. | FD-01 → CX |
| R-MD-19 | Shall | Data-quality flag on every value: observed, inferred, carried, imputed, quarantined; live-state values also carry the grade confirmed (observed and agreed by a second sensor) or unknown (nothing reliable, stored as the explicit value unknown), proposed in schema/live\_state\_changes.yaml (see R-SR-24) | label | None | 100% of values carry one | DQ, DT-07 → every model filter |
| R-MD-20 | Should | Broadcast network and graphics package ID per game | label | None | Present for every game | VI → SY-01 OCR templates |

## Player identity and appearance layer

A player is identified by a stack of cues voted over many frames; no single cue carries it. At broadcast distance a face is a few pixels, so identity comes from the jersey, the lineup and the body, not from face recognition.

**Cues, in the order the system checks them**

1. Team, from jersey color clustered per game (no labels needed).
2. The five players on the floor, from play-by-play substitutions: the tracker only has to choose among those five, not the whole roster.
3. Jersey number, front and back, read whenever visible and voted across frames.
4. Height and build relative to others, once court calibration gives a scale.
5. Per-game appearance: shoes, headbands, tights (never skin, hair, face, tattoos or protective equipment).
6. Movement signature: speed, gait, shooting hand, favorite spots.
7. Role context: who brings the ball up, who sets the screens.

**Reference pack per player**

- ESPN roster data, for human checking of the model's labels (no headshots, D13)
- 50 to 200 confirmed broadcast crops per player per season, collected by the labeling loop (section on human-in-the-loop)
- A per-game appearance card filled at tip-off: shoe color, sleeve, headband

**Your idea: studio-style images generated with Nano Banana**

- Listed, not cut. My view: generated images can invent details that are not on the real player, and the model must learn from what broadcast frames actually show. Where it could help: synthetic kit and lighting variants to make team-color classification robust across arenas.

**Checks**

- Identity accuracy per player per game against a hand-labeled sample
- Every identity switch logged and reviewed

**Hard cases identity must survive**

- Every body orientation: facing the camera, back turned, side-on left and right, bent over, mid-jump, on the floor
- Number partly hidden: one digit visible, number folded by the jersey, arm across the chest; partial reads are kept as evidence, not discarded
- Small players in frame: a player standing 28 m from the camera may be only tens of pixels tall; the minimum readable size is measured, not assumed
- Motion blur at 30 fps on fast cuts; prefer 60 fps recordings
- Two players stacked or crossing during a screen; identity is re-confirmed after every crossing
- Same number on both teams; team color decides first
- Uniform variants: home light, road dark, alternates, throwbacks, warm-up shirts, shooting shirts at the bench
- Arena lighting and floor glare that shift jersey color; color is normalized per arena
- Players re-entering after a substitution, a timeout or a camera cut
- Referees in striped shirts, coaches, mascots and band members on the floor during stoppages; excluded by class, not by luck

**Identity outputs**

- Per frame: player ID + confidence; per possession: identity agreement with the play-by-play lineup
- Per game: a confusion list (which pairs of players the model mixes up), sent to the review queue
- Per season: accuracy per player, so weak identities get more labels

**Requirements (testable): identity**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-ID-01 | Shall | Player ID + confidence for every on-court player detection, every main-camera frame | roster ID; 0–1 | A player shorter than the measured readable size (R-ID-05) may be "unresolved"; counted separately, never guessed | 0 swap events of locked labels on hand-verified tracks of 6 games x 20 live minutes (OD-8), reported with its exposure and the bound of 1.0 swap events per game; the 1,862 player-frames balanced over the seven slices carry coverage per slice only; locked coverage reported per game against a coverage target set by Aldemir | Tracking, PBP, OCR → every player metric |
| R-ID-02 | Shall | Identity accuracy reported per body orientation: facing camera, back turned, side left, side right, bent over, airborne, on the floor | % per slice | Slices are labelled to 405 player-frames per slice for the recall gate and 266 per slice for identity coverage before the test counts; the on-the-floor slice is reported with its interval (about 60 exist on three games) | Every slice ≥ 90% (proposal) | Pose labels → ID-01 |
| R-ID-03 | Shall | Identity chosen only among the 5 players PBP puts on the floor for that team at that clock; no two tracks share an ID in a frame | constraint | Substitution windows (config sub\_window\_s, initial 8.0 s, re-set from the measured lag) allow both players | 0 violations per game | PBP lineups → ID-01 |
| R-ID-04 | Shall | Jersey number per crop (front and back, partial digits kept) and a voted number per track | digits; 0–1 | Folded or covered numbers stored as partial evidence | Precision of emitted track-level numbers ≥ 99% on tracks longer than 2 s, with the share of tracks left without a number reported; per-crop accuracy reported by visibility class (proposal) | OCR model → ID-01 |
| R-ID-05 | Shall | Measured minimum player height in pixels at which number reading reaches 90% | px | Separate value per source (YouTube, B1G+) | Curve of accuracy vs pixel height on gold-v1 with the threshold marked | Gold-v1 → ID-01, VI capture standard |
| R-ID-06 | Shall | Identity re-confirmed after every crossing or stack (two same-team tracks within 1.0 m) | event; s | None | Share of crossings re-confirmed within 2 s reported over all crossings, its target set after gold-v1 (harness: 24% / 15% on good video at position error 0.15 / 0.30 m); 0 swaps of locked labels per game (OD-8, 25 Oct); a box that cannot be re-confirmed carries HOLD | Tracking → ID-01, sets |
| R-ID-07 | Shall | Identity restored after camera cuts, replays, timeouts and substitutions | s | Long stoppages (> 60 s) restart from the PBP lineup | Median restore time after the main camera returns, over all players in view (players never restored before the next cut count as longer than the horizon); reported until gold-v1, target set then | ID-03, DT re-ID → ID-01 |
| R-ID-08 | Shall | Same number on both teams resolved by team first | constraint | None | 0 cross-team swaps on gold-v1 | Team classifier → ID-01 |
| R-ID-09 | Shall | Identity agrees with the PBP lineup per possession | % possessions | None | ≥ 99% of possessions (proposal) | ID-01, PBP → lineups, chemistry |
| R-ID-10 | Shall | No face recognition: no face model, no face embedding and no face crop stored; skin tone, hair colour and texture, ethnicity, race, health status and tattoos are never identity cues; appearance crops are torso and legs with skin masked (config/identity\_pack.yaml standing constraints) | audit | None | Feature and model inventory contains no face component | Design → RG |
| R-ID-11 | Shall | Per-game confusion list (which player pairs are mixed up, how often) | pairs; count | None | Present for every processed game and sent to HR | ID-01 → HR |
| R-ID-12 | Should | Per-game appearance card filled at tip: shoes, headband, tights (no protective equipment: no tape, wraps, braces or sleeves) | labels | Unseen items left blank | Card exists for each processed game | Video → ID tie-breaks |
| R-ID-13 | Should | Build, height and movement signature used as tie-breakers, kept only if they help | ablation % | None | Ablation on gold-v1 shows ≥ 0.5 point gain, else the cue is switched off | Tracking → ID-01 |
| R-ID-14 | Should | Per-player season accuracy report; players below target get more labels first | % per player | None | Report per season; label queue ordered by it | ID-01 → HR |
| R-ID-15 | Should | Synthetic kit and lighting images (named generator, version logged) are tested for team-assignment only, after the P1 baseline passes, never for identity. (rev. 18 Oct) | ablation % | Not before the P1 baseline passes; never for identity | Kept only if team-assignment accuracy on real gold frames rises by >= 0.5 points (initial value, to calibrate, matching R-ID-13). | Generated images → GT2 |
| R-ID-16 | Should | Appearance cards do not record protective equipment (health-adjacent; no health cue is used for identification); no load, availability or injury model reads the field. (added 18 Oct; was N-ID-01) |  |  | Field present on 100% of cards ('none' allowed); item-level agreement >= 85% on 100 labelled player-games (proposal); an import/feature-registry test shows 0 non-ID consumers. | Lands in: appearance\_cards.protective\_equipment |
| R-ID-17 | Shall | A detection carries a player id only when its posterior reaches the lock threshold; otherwise it carries HOLD with its candidate list. Locked labels never swap. A flagged probable tier may exist offline for viewers and never feeds a statistic (owner rule 23 Oct; OD-8, 25 Oct). | id or HOLD | None | 0 swap events of locked labels on the gold sample; probable-label error rate and coverage gain reported apart from locked coverage. | Identity pack → every player metric |
| R-ID-18 | Shall | A game feeds player-level numbers only if recorded at >= 1080p and >= 59.94 fps; below that it feeds team-level numbers only, or probable-only player labels (OD-9, 25 Oct). | px; fps | None | Every game in a player-level output passes the recording check. | Registry, video → every player metric |
| R-ID-19 | Shall | The live panel shows a locked label or HOLD with the candidate list, never a provisional or probable label (OD-10, 25 Oct). | label | None | 0 probable labels in the live panel log. | Identity → PR-15 |
| R-ID-20 | Shall | Identity state per player: lock when he enters the frame and the evidence allows, keep through occlusion, re-confirm after every crossing, release when he leaves the frame (Aldemir 23 Oct). | state | None | State-machine rule tests of the identity pack pass. | Identity pack → ID-01 |
| R-ID-21 | Shall | A player who leaves the picture is expected back in the same ten until a stop passes. Per team and time the engine states who must be on the court and has not been seen, who may be, and how many places are free. A track that enters the frame can only be one of the players the rows allow to enter, and only if he can have reached the entry point from his last place at the physics speed limit. After a stop at which his team changes players (a whistle or a timeout with a substitution row), the expectation is released and made again from the rows; the labels of that team are released, and a stop with five entering is the mass-substitution case. The line-up is a prior and a veto, never a creator: elimination alone never locks (identity pack 0.2.0, P07 and SM-2). (Aldemir, 4 Dec 2026) | players; m; s | Within 3 s of a stop at which a team changes, the answer is the union of both line-ups. | The engine's entering set holds the true player in every seeded re-entry case (tests/reason); 0 locks made by elimination alone; a re-entering player carries a locked label again only by the rules of R-DT-06 and R-ID-17. | docs/build/STREAM\_F.md → R-DT-06, R-ID-17, R-ID-20 |

## Video ingest and quality

Only frames from the main wide game camera go to tracking; everything else is detected and set aside first.

**Capture standard**

- Sources: March Madness YouTube replays, your B1G+ screen recordings, later MSU film
- Record at native resolution (1080p minimum), constant frame rate; 59.94 fps for any game that feeds player-level numbers (OD-9), 29.97 fps otherwise, no rescaling, high bitrate
- Keep the audio: whistles, buzzers and crowd noise are event cues
- File name: date, opponent, source; linked to the game registry ID

**Per-game intake checks**

- Length matches a full game, no dropped or frozen frames, no letterboxing, overlays noted

**Shot classification (every frame)**

- Main wide camera, tight close-up, replay, slow motion, crowd, bench, studio, commercial, graphic
- Replay detection from the network's replay wipe and slow-motion cues

**Coverage score**

- Per frame: players visible out of 10, share of the half-court in view, camera zoom level, ball visible or not
- Per possession: average of the above, number of camera cuts, occlusion level
- High-coverage possessions are used first; low-coverage ones are imputed and flagged

**Audio features**

- Whistle and buzzer detection to cross-check events
- Crowd loudness as a possible home-crowd measure

**Requirements (testable): video ingest**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VI-01 | Shall | R-VI-01a: Native >= 1080p without rescaling (lower: tier 2 in the registry). (split 18 Oct) | px; fps | YouTube replays below 1080p accepted, marked "tier 2" in the registry | probe height >= 1080 px or tier-2 tag. | Recording → every vision gate |
| R-VI-01b | Shall | Constant frame rate at the source's own rate; 29.97 fps files are accepted for team-level numbers and probable-only labels; player-level numbers need >= 1080p and >= 59.94 fps (OD-9, 25 Oct; 1080p60 does not exist for the 2025-26 condensed replays); 59.94 fps is used when a source offers it; every timing requirement states its tolerance in frames at the file's rate. (split 18 Oct) |  |  | frame-interval spread < 1 ms; fps listed in the intake report; player-level outputs use only games recorded at >= 59.94 fps (OD-9). |  |
| R-VI-01c | Shall | Original audio track kept. (split 18 Oct) |  |  | audio stream present with duration within 0.1 s of video. |  |
| R-VI-02 | Shall | Intake report per file: length vs expected, dropped and frozen frames, letterboxing, overlays, edit type (full broadcast, condensed replay, highlights), the cut map of video stretches vs game-clock ranges (stored in the cut-map table of R-VI-17) with every removed dead-ball span typed (timeout, media timeout, free-throw routine, review, half time) and flagged not\_in\_footage, and the live-play share in main wide. (rev. 18 Oct) | s; % frames | None | Both pilot games: cut map covers 100% of the 2,400 s of game clock; every game-clock discontinuity >= 1 s found against a hand check; frozen live-play segments listed (Louisville 2.3 s at 2,302.6 s); 0 removed spans imputed as "nothing happened". | Video → FD-09 |
| R-VI-03 | Shall | Camera shot type per frame (9 classes) | label | None | Main wide camera: precision ≥ 99%, recall ≥ 97% on gold-v1 (proposal); precision ranks first because a wrong frame poisons tracking | Video → DT, every layer's filters |
| R-VI-04 | Shall | Replay and slow-motion segments detected and kept out of live tracking | segments | None | 0 missed of the 299 replay segments of six games; 0 events created from replay frames | VI-03 → SY, EV |
| R-VI-05 | Shall | Coverage score per frame and per possession, from players visible of 10, half-court share in view, zoom, ball visible | 0–1 | None | Formula fixed in config; recomputing gives identical values | Tracking → DT imputation, HR |
| R-VI-06 | Shall | Usable-possession flag = coverage score (R-VI-05) >= a threshold in config (initial value 0.6, to calibrate on 3 games), and the share of usable possessions per game. (rev. 18 Oct) | flag; % | Thresholds are proposals until measured on 3 games | Report on 100% of games; on gold-v1, possessions flagged usable have tracking recall >= the R-DT target (to calibrate). | VI-05 → value, sets |
| R-VI-07 | Shall | Mask per frame for broadcast graphics (score bug, lower thirds, replay wipes) | pixel mask | None | Detections inside masks are dropped; 0 false players from graphics on gold-v1 | Video → DT |
| R-VI-08 | Should | Audio kept and aligned with video | ms offset | Silent sources: audio features off | Offset ≤ 40 ms on a whistle check | Video → AU, RF |
| R-VI-09 | Shall | Raw video never edited or overwritten | hash | None | Hash matches FD-09 at every audit | Drive → RG |
| R-VI-10 | Should | Source comparison on the first B1G+ recording: resolution, fps, bitrate, compression artefacts vs a YouTube replay of the same game type | px; fps; Mb/s | None | Report before the 2026-27 recording plan is fixed | Recording → VI-01 |
| R-VI-17 | Shall | Each video file has a cut map: video stretches with the game-clock range they cover and the cut type (commercial, timeout trim, half time trim, replay insert). (added 18 Oct; was N-VI-01) |  |  | Covers 100% of game clock for both first games; stretches of live play never overlap in game clock. | Lands in: new table video\_segments |
| R-VI-18 | Shall | Store per frame which pipeline stages ran (bitmask), so "not processed" differs from "nothing found". (added 18 Oct; was N-VI-02) |  |  | 100% of frames carry the mask; a detection count of 0 with the detector bit unset is never read as "no players". | Lands in: frames.stage\_mask |
| R-VI-19 | Should | Every frame carries a camera-view label (main high side, reverse angle, baseline low, end high, backboard, rail, skycam, handheld iso, bench, crowd, studio, graphic) from the recovered camera centre where mapping resolves and from an image classifier otherwise; the 9-class shot type is unchanged. (added 18 Oct; was N-VI-03) |  |  | >= 90% correct on 500 labelled non-main frames (proposal); camera-centre rules unit-tested on the registered cameras. | Lands in: frames.camera\_view |
| R-VI-20 | Should | Replay segments are linked to the live event they replay with the time offset (s) and camera view, as evidence for reviewers and labellers only. (added 18 Oct; was N-VI-04) |  |  | >= 90% of replay segments linked on 3 games (proposal); 0 statistics computed from rows with events.from\_replay\_frame = true. | Lands in: frames.replay\_of\_event\_id; frames.replay\_offset\_s |
| R-VI-21 | Should | Broadcast stat graphics are read as weak labels (kind, text, parsed fields, subject player, confidence) in the score-reading table and every disagreement with the state record raises a flag; graphics never overwrite state. (added 18 Oct; was N-VI-05) |  |  | >= 95% character accuracy on 200 labelled graphics (proposal); 100% of disagreements logged as scoreboard\_flags. | Lands in: scoreboard\_ocr.graphic\_kind; scoreboard\_ocr.graphic\_text\_raw; scoreboard\_ocr.graphic\_parsed\_json; scoreboard\_ocr.graphic\_subject\_player\_id |
| R-VI-22 | Should | Each venue row lists its secondary cameras with view kind and estimated 3-D centre (m), from frames whose court mapping resolves, so non-main frames can be mapped later. (added 18 Oct; was N-VI-06) |  |  | Every registered camera has >= 20 supporting frames; centre within 2.0 m of a hand estimate from seating charts or broadcast stills for >= 90% of cameras (proposal). | Lands in: venues.secondary\_cameras |

## Court geometry, defined as math (metric)

Every position is in metres from the centre of the basket being attacked, and every named spot is a range of distance and angle, not a word. Names are labels on the math, kept only for reading.

**Coordinate system**

- Origin: the point on the floor directly under the centre of the attacked rim
- x axis: along the baseline, positive to the attacker's right when facing the basket
- y axis: from the baseline toward half-court
- Polar form: r = √(x² + y²) in metres; θ = atan2(y, x) in degrees, so 0° is the right baseline, 90° is straight out to the top of the key, 180° is the left baseline
- The other half is mirrored into the same frame, so every possession of both teams is compared in one system
- Stored to 1 cm, reported to 0.1 m

**Court constants and named spots**: exact values, rule citations and every spot definition live in config/named\_spots.yaml (0.3.4, checked against the 2026-27 rules book on 11 Nov 2026): rim centre 1.6002 m from the end line; lane outer edges x = ±1.8288 m; free-throw line far edge 4.191 m from the rim centre; three-point line outside edge 6.7501 m (6.6008 m in the corners; the line is a two-point area); restricted area outer edge 1.2700 m; frontcourt y ≤ 12.700 m. The two tables that stood here are replaced by this pointer.

(Named-spot table replaced by the pointer above: config/named\_spots.yaml.)

- The elbow sits at 66.4° from the baseline (point (1.83, 4.19) m, r 4.57 m); "45" in coaching speech means the wing, not the elbow (config/named\_spots.yaml).
- Threes above the break by folded angle m: wing three m ≤ 60° (45° is its middle), slot three 60° < m ≤ 80°, top three m > 80° (config/named\_spots.yaml).

**Bins and grid (your angle idea, made exact)**

- Angle sectors every 15° (12 sectors across 0°–180°); 5° sectors for shot analysis
- Distance rings every 0.5 m from the rim to half-court; full-court rings for transition
- Rays at 0°, 30°, 45°, 60°, 90°, 120°, 135°, 150°, 180°: the diagonals and named angles
- Parallels: lines of constant x (parallel to the sideline) and constant y (parallel to the baseline) every 0.5 m
- Fine grid: 0.25 m × 0.25 m cells over the full court (115 × 61 cells) for heat maps and storage

**Relative geometry, computed every frame**

- Ball-handler frame: each player's distance (m) and bearing (degrees) from the ball-handler, with 0° pointing at the basket
- Defender to attacker: distance, goal-side or not, angular offset from the attacker–basket line
- Passing lane: the nearest defender's perpendicular distance (m) from the passer–receiver line and the angle at the passer
- Driving lane: angular width (degrees) of the open cone from the ball-handler to the rim
- Screen: screen angle relative to the handler's path, contact distance (m), screen duration (s)
- Spacing: mean pairwise distance of the four off-ball attackers (m), area of their convex hull (m²), each attacker's distance to the nearest defender
- Shot: release r and θ, contest distance (m), defender closing speed (m/s), shooter's facing angle to the rim
- Body facing: torso direction (degrees) relative to the basket and to the ball, from pose
- Strong side and weak side: sign of the ball's x

**Calibration**

- Court keypoints every frame (lane corners, free-throw line ends, arc ends, half-court line, centre circle, rim)
- Camera-to-court mapping per frame with lens distortion, smoothed over time; camera pan, tilt and zoom estimated
- Per-arena template for floor graphics, paint and glare
- Direction of play per half from the mapping plus the halftime switch
- Target accuracy to validate: median position error ≤ 0.30 m in the half-court

**Later, needs 3D**

- Ball height from its arc against the 3.05 m rim, release height, jump height

**Requirements (testable): court geometry**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CG-01 | Shall | Court constants held in the rules-edition file of R-RL-01, filled from the exact values of config/named\_spots.yaml and verified against the current NCAA men's rulebook (config/court\_ncaa\_men.yaml retired), each with its rule citation, and verified: true (without "(today the file says verified: false, so this fails)".) (rev. 18 Oct) | m; s | None (today the file says `verified: false`, so this fails) | 100% of constants cite a 2026-27 rule; file marked verified by Aldemir. | Rulebook → every position |
| R-CG-02 | Shall | Coordinate frame: origin under the attacked rim, θ = 0° right baseline, other half mirrored | m; degrees | None | Unit tests: elbow gives r = 4.57 m, θ = 66.4°; mirroring a point twice returns it | Geometry module → everything spatial |
| R-CG-03 | Shall | Camera-to-court mapping for every main-camera frame, with lens distortion, smoothed over time | 3×3 map per frame; m error | Fewer than 4 visible keypoints → interpolated from neighbours and flagged | Half-court error: median ≤ 0.30 m, 90th percentile ≤ 0.60 m on gold floor points (294 frames from the three core games, three arenas; the 90th-percentile limit is the gate; the median and the figure per arena are reported with their intervals) (proposal) | Keypoint model → all positions |
| R-CG-04 | Shall | Player ground point taken at the feet, not the box centre (rev. 18 Oct) | m | Airborne players: last floor contact, flagged airborne | Foot-point ground error on gold-v1: median <= 0.30 m and p90 <= 0.60 m (initial values from R-CG-03, to calibrate); airborne frames flagged 100%. | Pose → CG-03 tests, positions |
| R-CG-05 | Shall | Every player, every frame: x, y, r, θ, court\_region, coaching spot, nearest landmark, 15° sector and 0.5 m ring, all from config/named\_spots.yaml | m; degrees; labels | Off-screen players carry imputed values with uncertainty (DT rows) | All labels recompute identically from x, y; the unit tests of config/named\_spots.yaml pass | CG-03 → sets, defense, value |
| R-CG-06 | Shall | Basket attacked and direction of play per half | label | Overtime direction read from video, not assumed | 100% correct on gold games | Mapping, PBP → MD, possessions |
| R-CG-07 | Shall | Relative geometry every frame: ball-handler frame, defender–attacker relation, passing-lane distance, driving cone, spacing, hull area (list each relative-geometry quantity with its unit in config so each has its own unit test.) (rev. 18 Oct) | m; degrees; m² | Undefined when no one controls the ball; stored as "none" | Each of the 6 quantities within 0.01 m / 0.1° / 0.01 m² of hand calculation. | CG-05 → sets, defense, value |
| R-CG-08 | Shall | Every position row stores x, y to 0.01 m and its 1-sigma uncertainty position\_sigma\_m (m) from the court mapping and the ground-point estimate; reports round to 0.1 m and show only values with sigma <= 0.5 m (others marked low confidence). (rev. 18 Oct) | m | None | On gold-v1 hand-labelled ground points per court zone: the stated 68% interval covers 60-76% and the 95% region covers 90-98%. | Schema → EN |
| R-CG-09 | Should | Wing, slot, top and post-zone cut-offs checked against where players actually stand | degrees; m | None | Histogram of player θ on 3 games; cut-offs revised by logged change if a mode crosses one | Tracking → MD-10 |
| R-CG-10 | Should | Per-arena floor template (logos, paint, glare zones) | template | New arenas built on first visit | Mapping error in that arena meets CG-03 | Arena registry → CG-03 |
| R-CG-11 | Should | Ball height, release height and jump height in 3D | m | Only after BL rows pass | Error ≤ 0.15 m on hand-measured shots (proposal) | Ball track, rim → shot physics |
| R-CG-12 | Shall | Court config holds every line width and mark of Rule 1 with its citation: boundary lines 0.0508 m, centre circle radius 1.83 m, lane space marks and neutral zones, coaching box, backboard face 1.22 m from the end line, backboard 1.83 m x 1.07 m, ring inner diameter 0.4572 m, 28-ft throw-in marks (8.53 m), designated-spot width 0.91 m. (added 18 Oct; was N-CG-01) |  |  | Each constant present with a rule citation and verified: true; geometry unit tests reproduce each mark within 0.01 m. | Lands in: Add keys to the court block of config/vocab/rules\_edition.yaml (line\_width\_m, centre\_circle\_radius\_m, lane\_space\_marks\_m, backboard\_face\_from\_end\_line\_m, backboard\_width\_m, backboard\_height\_m, ring\_inner\_diameter\_m, throw\_in\_mark\_from\_end\_line\_m, coaching\_box\_m). |
| R-CG-13 | Shall | The restricted-area membership test uses the outer edge of the arc, r <= 1.270 m (1.2192 m inner radius + 0.0508 m line), with straight segments to the backboard face at y = -0.381 m; the frontcourt test uses the near edge of the division line (y <= 12.700 m in the attacked-rim frame: a point exactly on that edge is frontcourt, Rule 9-12.2). (added 18 Oct; was N-CG-02) |  |  | Unit tests: feet at r = 1.25 m return inside the restricted area; a foot at y = 12.71 m returns backcourt. | Lands in: config/vocab/court\_constants\_proposed.yaml; src/msu\_alpha/geometry.py |
| R-CG-14 | Shall | config/named\_spots.yaml is the one source of every spot, zone and position label; every `*_spot` column holds a court\_region label or `unknown`, never null. | label | Missing x or y: `unknown` | 100% of `*_spot` columns take values from the court\_region labels plus `unknown`; 0 label definitions outside the dictionary (lint). | Named spots → every spatial row |
| R-CG-15 | Shall | Each player has one single-winner coaching spot per frame (player\_positions.named\_spot), and the state stores frame\_team (home, away, none), the team whose attacked basket defines the frame. | label | No team control: frame\_team = none | One named\_spot per located player-frame; frame\_team on 100% of state frames. | Named spots, state → sets, defense |
| R-CG-16 | Shall | Spot labels follow the rules layer of config/named\_spots.yaml: reference point, hysteresis, dwell, airborne (last floor contact) and occlusion rules. | label | None | Rule tests of the dictionary pass; label changes per player-minute on gold frames reported. | Named spots → every spatial row |
| R-CG-17 | Should | Crosswalk labels to other providers' shot maps (NBA, CTG, pbpstats, Basketball-Reference) are stored beside court\_region for every shot. | label | Providers without a published definition: none | Every shot carries each crosswalk label; partition tests pass on the 0.05 m grid. | Named spots → comparisons, scouting |
| R-CG-18 | Should | All exact spot rules for 10 players and the ball run inside one frame period (median 1.18 ms and 95th percentile 2.66 ms per frame, measured on 20 Nov 2026 with config/named\_spots.yaml 0.3.4: 518 exact rules, 10 players and the ball; frame period 33.37 ms at 29.97 fps). | ms per frame | None | Evaluator time per frame logged; p95 below one frame period. | Named spots → compute |
| R-CG-19 | Shall | Per-player relative layer beside the attacked-rim base frame (which does not change): for every located player, distance (m) and bearing (degrees) to the rim, to the ball and to his matchup (rim\_dist, rim\_bearing, ball\_dist, ball\_bearing, matchup\_dist, matchup\_bearing in config/named\_spots.yaml rule\_continuous\_coordinates). A bearing is the direction from the player to the target in the frame's own axes, in (-180, 180\], and 90 at zero distance (named-spot decision 12, 23 Oct 2026). | m; degrees | Ball or matchup missing: its two values are empty (null), never 0 | The 51 value probes of config/named\_spots.yaml pass within 0.0005; values are null without their context. | Named spots → defense, movement grammar |

**Rulebook check of the court constants (2026-27 NCAA Men's Rules Book, saved in `docs/rules/`, 18 Oct)**

Every constant in the court block of `config/vocab/rules_edition.yaml` matches the rulebook; the block can be marked verified once Aldemir agrees (`config/court_ncaa_men.yaml` is a pointer only).

| Constant | Rulebook text | Metres | Config |
| --- | --- | --- | --- |
| Court | Sidelines 94 ft, end lines 50 ft | 28.65 × 15.24 | Match |
| Backboard face | 4 ft inside each end line | 1.22 | — |
| Rim centre from end line | Ring 6 in from the backboard face + 9 in radius (18 in ring) → 63 in | 1.60 | Match (1.575 m in one research file is wrong) |
| Lane width | 12 ft to the outside of the lane lines | 3.66 | Match |
| Free-throw line | Far edge 15 ft from the backboard face → 13.75 ft from rim centre | 4.19 | Match |
| Three-point line | 22 ft 1¾ in from the basket centre; 21 ft 7⅞ in in the corners | 6.75; 6.60 | Match |
| Restricted-area arc | 4 ft radius from the basket centre to the inside edge | 1.22 | Match |
| Throw-in mark | 28 ft line (rule 7-3.2.b, 2025-26 change) | 8.53 from the end line | Add to config |

## Detection and tracking

The tracker always knows 10 players are on the floor; when it sees fewer, it records which ones are missing, which edge they left by, and where they probably are.

**Detect every frame**

- Players, referees, ball, rim and backboard, scoreboard; bench players and coaches detected and excluded
- Team label per detection: team A, team B, referee, other

**Track**

- Persistent ID per player across frames, through screens, crossings and occlusion
- Re-identification after camera cuts and replays
- Speed, acceleration, distance covered, direction changes, stops and starts
- Pose: body facing, stance, hands up (contest), jump, hips square or turned

**Player count check (your idea)**

- Every frame: count each team's players in view; expected 5 and 5
- Fewer than 10 → list exactly who is missing, using the on-court lineup from play-by-play

**Frame-exit memory (your idea)**

- When a track leaves the left or right edge, store exit side, court position, speed and heading
- While off-screen, predict where that player is from the exit state, the camera's movement and teammates' positions
- When someone re-enters on that side, match them to the stored track first
- Your fast-break example: if the last defender left the frame running toward the far rim, the system knows a defender is already waiting there, so a "3 on 2" is really a "3 on 3"

**Off-screen imputation**

- Estimate missing players from last-seen state plus the team's typical shape (Graph Imputer approach, trained on full-court tracking where every player is known)
- Carry uncertainty: a likely area, not a single point

**Ball**

- Position, who holds it, dribble vs held vs in flight, pass start and end, shot release

**Confidence**

- Every output carries a confidence score; low confidence feeds the flag queue

**Validation gates, bottom up (each must pass before the next is built)**

1. Player detection: every player found in every orientation (front, back, both sides, airborne, on the floor)
2. Team assignment: MSU vs opponent vs referee, per frame
3. Jersey number reading: from front and back, including partial reads
4. Ball detection: in hand, dribbled, passed, shot, loose, out of bounds
5. Scoreboard reading: clock, shot clock, score
6. Offense and defense side: which team attacks which basket, every second
7. Referee calls: whistle, signal, and the call type matched to play-by-play
8. Court mapping and game state: positions in metres, persistent tracks, off-screen estimates (named 18 Oct). Only then: actions, sets, schemes, value

**Vision gate acceptance targets (all numbers are proposals to calibrate on gold-v1)**

A gate passes when every Shall row listed for it passes on gold-v1 and still passes on one unseen game; a row passes when the lower end of the 95% interval of its measured value (R-VA-20) is at or above its target, with no slack (a tier-99 row: 0.99, R-VA-19), with the point estimate and the gold version printed beside it. Gate 8 is court mapping and game-state tracking (approved by Aldemir, 18 Oct), so all eight gates are vision gates. Gate 8 runs alongside gate 1 because every later gate needs positions in metres.

| Gate | Passes when | Proposed targets | Rows |
| --- | --- | --- | --- |
| G1 Player detection and filtering | Every on-court player found in every pose; everyone else excluded | Recall ≥ 99%, precision ≥ 98%; non-players excluded ≥ 99%; recall ≥ 97% in every orientation slice | R-DT-01, R-DT-02, R-ID-02 |
| G2 Team assignment | MSU, opponent, referee, other | ≥ 99% overall; ≥ 97% for every jersey pairing | R-DT-03 |
| G3 Jersey numbers and identity | Number per track, identity per frame | Track-level number precision ≥ 99% with the share left without a number reported; 0 wrong locked labels (OD-8) with locked coverage reported and its target set after gold-v1; every orientation ≥ 90% (R-ID-02); 0 swaps of locked labels per game (OD-8, 25 Oct) | R-ID-01 to R-ID-09 |
| G4 Ball | Position, holder, state, event times | Visible-ball recall ≥ 90%; holder ≥ 95%; state ≥ 93%; ≥ 90% of events within ±0.1 s | R-BL-01 to R-BL-07 |
| G5 Scoreboard and sync | Clocks, score, PBP alignment | Game clock exact ≥ 99%; score 100% at scoring events; ≥ 98% of PBP events within ±1 s | R-SY-01, R-SY-02, R-MD-08 |
| G6 Offense side and ball control | Basket attacked, control state, possessions | Basket attacked 100%; control state ≥ 95% of frames; possessions within ±2 of PBP | R-CG-06, R-MD-02, R-MD-04 |
| G7 Referee calls | Whistles, link to PBP, foul records | Whistle recall ≥ 95%; ≥ 95% linked; foul type and players equal PBP | R-RF-01 to R-RF-03 |
| G8 Court mapping and game state | Positions in metres, tracks, off-screen estimates | Mapping median ≤ 0.30 m, 90th percentile ≤ 0.60 m; HOTA ≥ 0.70; off-screen median error ≤ 2.0 m at 2 s; game-state score (GS-HOTA) reported | R-CG-03, R-CG-04, R-DT-04, R-DT-07 |

**Gold-v1, the test set every gate uses**

- 3 games from different arenas and jersey pairings, plus 1 unseen game for the hold check
- Gold-v1 is the label sets of config/gold\_v1: 3 core games, 1 hold game, 3 extra games for the sets that need 5 or 6, 9 clock-only games and 1 source-tier replay; each set states its labels, its clusters and the bound its sample supports (2,000 sparse player-frames cannot show a swap, 200 floor frames fall short of the gate tolerance, and every possession is more than gate 6 needs)
- Frozen once labelled; never used for training (R-HR-07)

**Detection, deeper**

- Players in every pose: crouched defensive stance, post seal, boxing out, diving on the floor, airborne for a block
- Referees separated from players by class and stripe pattern; their positions tracked too (lead, trail, centre)
- Ball: tracked through hands, dribbles, passes and shots; size check (a basketball is about 0.24 m across) to reject heads and shoes
- Rim and net: net movement confirms a make; rim contact flagged for rebounds
- Broadcast graphics that hide players (score bug, lower thirds, replay wipes) masked out per frame

**Tracking, deeper**

- Positions per frame in metres, plus velocity (m/s), acceleration (m/s²), heading (degrees), jerk for sudden cuts
- Footwork events: plant foot, jump stop, pivot, first step direction
- Contact events: screen contact, box-out contact, collisions before a foul
- Camera motion estimated every frame so player motion is separated from camera motion
- Track quality score per player per second; gaps longer than a set time sent to imputation and the review queue
- Pile-ups and scrambles: identities resolved once players separate
- Jump balls, held balls, out-of-bounds plays and free throws handled as fixed formations with known positions

**Out-of-bounds plays (ball off the court)**

- Detect a throw-in while the ball is still outside the court: inbounder's position beyond the line, the referee handing over the ball, players setting a formation
- Classify: sideline or baseline; front court or back court; which team; after-timeout or not
- Record the 5-second count, the formation (stack, box, line, diamond), the set run, and the first-pass target
- Same for free-throw formations: who is on each lane spot and who leaks out after the shot

**Position descriptor: every player, every frame (your idea)**

- Cartesian position x, y in metres, plus distance r and angle θ from the rim
- Readable label on top of the math, always with its numbers: e.g. "corner three right, r 6.72 m, θ 4.3°"
- Post zone: low post (around the blocks) or high post (elbows and nail area); boundaries are proposals checked against film
- Nearest landmark within its capture radius (0.45-1.2 m, settled on film; config/named\_spots.yaml)
- Angle sector (15°) and distance ring (0.5 m)
- Defined and tested in config/named\_spots.yaml; the old geometry module is superseded when production starts (docs/data/named\_spots.md section 10)

**Movement grammar: from XY paths to named sets**

- Movement primitives detected from each player's XY path over time: stand, jog, sprint, cut (basket, backdoor, flare, curl, straight, shallow), set a screen (stationary with contact), use a screen, seal, relocate, lift, drift, rim run, sprint to the corner, closeout
- Each primitive stores start and end position descriptors, path shape (straight or curved, curvature), speed, duration, and direction relative to the basket and the ball
- Actions are primitives of two or more players in relation: a screen is a stationary screener plus a teammate passing within about 1 m of him
- Sets are sequences of actions. Names are compositional: a possession that matches no single named set is named by its parts, e.g. "Horns → Iverson → side pick-and-roll"
- Every set instance is stored both as its name and as its full action sequence, so nothing is lost when names disagree

**Requirements (testable): detection, tracking, formations**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DT-01 | Shall | Person boxes every main-camera frame, every pose (stance, post seal, box-out, diving, airborne) | box; 0–1 | Players fully hidden behind another: handled by DT-07 | On-court player recall ≥ 99% and precision ≥ 98% on gold-v1 (proposal) | Detector → all tracking |
| R-DT-02 | Shall | Person filter: each detection classed on-court player, referee, bench player, coach, other (fans, band, staff) | label | Players stepping out of bounds stay players | ≥ 99% of non-players excluded; ≤ 0.5% of on-court players excluded (smoke test saw a median 17 people per frame) (proposal) | DT-01 → DT-03, ID |
| R-DT-03 | Shall | Team label per detection: MSU, opponent, referee, other | label | Similar colours: colour normalised per arena first | ≥ 99% correct on gold-v1, every jersey pairing ≥ 97% (proposal) | Colour clustering → ID, every team metric |
| R-DT-04 | Shall | Persistent track per player across frames, screens, crossings | track ID | None | HOTA ≥ 0.70 on gold-v1; tracklets are cut at every ambiguity so none holds two people (identity pack); fragments per player per 10 min reported | DT-01 → ID, kinematics |
| R-DT-05 | Shall | Player count per team per frame and the list of missing players by ID | count; IDs | Non-main frames: not counted | Missing list equals lineup minus visible on 100% of gold frames | DT, PBP lineup → DT-06, DT-07 |
| R-DT-06 | Shall | Frame-exit memory: on every exit, side, position, speed, heading, time | m; m/s; degrees; s | Exits during a camera cut use the last main frame | Re-entering players carry their correct locked label within a stated time in a stated share of re-entries, with 0 wrong labels; the exit memory is a prior only, never a lock passed on by geometry alone (share and time set after gold-v1; pack OQ-8 proposal) | DT-04 → DT-07, TR |
| R-DT-07 | Shall | Off-screen position estimate per missing player stored at 10 Hz (not per frame) during live play, with a 95% region whose empirical coverage on re-appearing players is 90-98%; downstream models take it only through an is\_imputed flag, never as observed. (rev. 18 Oct) | m; m² | More than 10 s off-screen: region only, marked "weak" | 10 Hz rows for 100% of missing player-seconds of live play; coverage computed on >= 500 re-appearances is 90-98%. | Full-court tracking (SportVU, own all-10-visible frames) → TR, DF, VL |
| R-DT-08 | Shall | R-DT-08a: Velocity (m/s) and heading (degrees) per player from smoothed positions of a named body point (pelvis\_floor or ankle\_mid), filter and window named in config (R-PL-10), each with a propagated 1-sigma column. (split 18 Oct) | m/s; m/s²; degrees; m/s³ | Values beyond the physics.\* limits of R-IV-13 (10.0 m/s over >= 0.3 s; 12 m/s² over >= 0.5 s; K01) flagged as tracking errors | hand-timed runs (R-PL-13) give speed bias <= 0.3 m/s and SD <= 0.5 m/s on >= 20 runs; filter named and sigma present on 100% of rows. | DT-04 → PL, CO, sets |
| R-DT-08b | Should | Acceleration (m/s²) over windows >= 0.5 s with propagated sigma, released for analysis only where the K03 resolvability gate passes; jerk is not computed. (split 18 Oct) |  |  | stationary players show acceleration noise below 2.0 m/s² in >= 95% of seconds before release; 0 jerk columns. |  |
| R-DT-09 | Shall | Camera pan, tilt and zoom per frame, so player motion is separated from camera motion | degrees; zoom factor | None | Stationary players show < 0.2 m/s median apparent speed | CG-03 → DT-08 |
| R-DT-10 | Shall | Pose per player per frame: torso facing, stance, hands up, airborne | degrees; labels | Players under the readable size: pose "unresolved" | Facing error ≤ 20° median on gold-v1 (proposal) | Pose model → ID-02, CO, DF |
| R-DT-11 | Shall | Track quality per player per second; gaps over 1 s sent to imputation and HR | 0–1 | None | Every gap > 1 s has an imputation row and a queue entry | DT-04 → HR |
| R-DT-12 | Shall | Officials tracked with role (lead, trail, centre in three-person crews; lead and trail in two-person crews, Rule 2-1.1.a) per second with role confidence and floor position (m), and at 10 Hz in the 2 s around each whistle; role changes stored as rotation events. (rev. 18 Oct) | label; m | None | Role correct in >= 90% of 200 labelled seconds (proposal; 95% target after the CCA manual check), reported by crew size; rotations and post-foul switches found within ±1.0 s on >= 85% of 100 labelled rotations (from R-RF-15); position within 1.0 m of gold when on the main camera. | DT-02 → RF |
| R-DT-13 | Shall | Free-throw formation: occupant of every lane spot, who leaks out after the release | IDs per spot | None | Occupants correct ≥ 95% of free throws (proposal) | DT, ID → transition, rebounding |
| R-DT-14 | Shall | R-DT-14a: Throw-in event while the ball is out of bounds: side, half, team, after-timeout flag, first-pass target. (split 18 Oct) | labels; s | Throw-ins hidden by a camera cut: side and team from PBP, formation "unseen" | >= 95% of throw-ins found, attributes >= 95% correct. | BL, DT, RF → BLOB and SLOB sets |
| R-DT-14b | Shall | 5-second throw-in count (Rule 7-6.6) from the official's hand-off to release. (split 18 Oct) |  |  | count within ±0.5 s of gold in >= 90% (initial value, to calibrate). |  |
| R-DT-14c | Shall | Formation label (stack, box, line, diamond, other). (split 18 Oct) |  |  | formation correct >= 85% (proposal). |  |
| R-DT-15 | Shall | Jump balls and held balls as events with formation: the two jumpers (IDs) and the positions of the other eight players at the toss (m). (rev. 18 Oct) | event; IDs | None | 100% matched to PBP; jumper IDs correct in >= 95% (initial value, to calibrate). | PBP, DT → events |
| R-DT-16 | Should | Footwork and contact events: plant foot, jump stop, pivot, first step, screen contact, box-out contact | events | Low-resolution frames skipped | Precision ≥ 80% on 200 labelled events (proposal) | Pose → sets, defense |
| R-DT-20 | Shall | Every position, speed, acceleration and heading value carries a propagated 1-sigma (position\_sigma\_m, speed\_sigma\_mps, accel\_sigma\_mps2, heading\_sigma\_deg) from mapping confidence, detection and the named filter; bias and SD measured on hand-timed runs and gold positions (R-PL-13) are propagated by simulation into every reported load and athletic interval. (added 18 Oct; was N-DT-01) |  |  | Sigma present on 100% of rows; 68% intervals cover 60-76% of hand-measured values per court zone; every load and athletic metric shows an interval that includes measurement error. | Lands in: player\_positions.position\_sigma\_m, speed\_sigma\_mps, accel\_sigma\_mps2, heading\_sigma\_deg; load\_stint\_bins, accel\_efforts, profile\_snapshots intervals |
| R-DT-21 | Should | Each touch stores stop type, pivot foot, first-step kind and direction (degrees from the player->rim vector) and gather step count from pose. (added 18 Oct; was N-DT-02) |  |  | Precision >= 80% on 200 labelled touches (as R-DT-16); pivot foot correct >= 85%; direction within 20 degrees median (proposal). | Lands in: touches.stop\_type; touches.pivot\_foot; touches.first\_step\_kind; touches.first\_step\_dir\_deg; touches.gather\_steps; touches.pre\_dribble\_lift\_suspected |
| R-DT-22 | Should | Each touch that starts a dribble from a hold flags a suspected pivot lift before the ball leaves the hand, as a count of possible travels; it never creates a violation row. (added 18 Oct; was N-DT-03) |  |  | Flag agrees with frame-by-frame gold on >= 80% of 200 labelled starts (proposal); 0 turnovers or violations created from the flag. | Lands in: touches.stop\_type; touches.pivot\_foot; touches.first\_step\_kind; touches.first\_step\_dir\_deg; touches.gather\_steps; touches.pre\_dribble\_lift\_suspected |

**Requirements (testable): ball**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-BL-01 | Shall | Ball position in the image every main-camera frame it is visible, with the 0.24 m size check | px; m | Ball hidden in hands: position = holder's hands | Recall ≥ 90% of visible-ball frames; precision ≥ 95% (proposal) | Ball detector → BL-02 to BL-07 |
| R-BL-02 | Shall | Ball holder per frame | roster ID | Contested and in-flight frames: none | Holder correct in ≥ 95% of controlled frames (proposal) | BL-01, DT → MD-02, EV, VL |
| R-BL-03 | Shall | Ball state per frame: held, dribbled, passed, shot, loose, out of bounds, dead | label | None | ≥ 93% of frames correct on gold-v1 (proposal) | BL-01, audio → MD-02 |
| R-BL-04 | Shall | Pass start and end, shot release and catch stored as frame index plus video\_ts\_ms, with the frame period (0.033 s at 29.97 fps) as stated resolution. (rev. 18 Oct) | s | None | 100% of rows carry a frame index; times within +/- 2 frames of the hand label on >= 90% of 300 labelled events per type (share initial value, to calibrate). | BL-03 → EV, CO latency |
| R-BL-05 | Shall | Make or miss per shot from rim, net and ball. (rev. 18 Oct) | label | None | Agreement with PBP after sync >= 99.5% (initial value, to calibrate); 100% of disagreements flagged for review (R-MB double verification). | Rim, net, PBP → EV, VL |
| R-BL-06 | Shall | Dribble count per touch | count | Dribbles hidden by occlusion: count marked "partial" | Within ±1 for ≥ 90% of touches (proposal) | BL-03 → EV, CO |
| R-BL-07 | Shall | Ball out of bounds detected, starting inbound pending | event | None | ≥ 97% matched to PBP and whistles (proposal) | BL-01 → MD-03, DT-14 |
| R-BL-08 | Should | Rim contact, front or back rim, airball | label | None | ≥ 85% on 200 labelled misses (proposal) | Rim, ball → rebounding, shooting |
| R-BL-09 | Shall | Every out-of-bounds throw-in row stores the Rule 7-2 cause, the player who caused it, the touch time, the exit point (m) and whether our team-level reading agrees with the call on the floor. (added 18 Oct; was N-BL-01) |  |  | Awarded team equals PBP on 100% of rows; last toucher correct on >= 90% of 200 labelled out-of-bounds plays (proposal); exit point within 0.30 m of a hand-mapped point on 50 plays; every 'simultaneous\_touch' row resolves to an arrow throw-in in PBP. | Lands in: restarts.oob\_cause; restarts.oob\_last\_touch\_player\_id; restarts.oob\_last\_touch\_ts\_ms; restarts.oob\_exit\_x\_fc\_m; restarts.oob\_exit\_y\_fc\_m; restarts.oob\_call\_agrees |

**Requirements (testable): vision foundation, added 18 Oct**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VI-11 | Shall | Scoreboard template per network graphics package (CBS, TNT and truTV, BTN, FOX and FS1, ESPN family, Peacock, B1G+) | template | A new package is queued for review before its games are processed | OCR passes R-SY-01 separately on every template in use | VI → SY-01 |
| R-VI-12 | Shall | Variable-frame-rate files mapped to one timeline with original timestamps kept; interlacing detected | ms | None | No duplicated or missing timestamps after mapping | VI-01 → every timing row |
| R-VI-13 | Shall | Camera registry per arena: main-camera side, approximate height, zoom range seen (main-camera side read from R-FD-11.) (rev. 18 Oct) | labels; m | New arenas added on first game | Calibration error per arena meets R-CG-03. | Arena registry → CG-03 |
| R-DT-17 | Shall | Non-players on the floor during dead balls (mascots, cheer, band, staff, trainers) excluded | label | None | 0 of the non-players on the floor in about 45 dead-ball stretches of the core games counted as players, reported with the bound of 3.8% | DT-02 → DT-05 |
| R-DT-18 | Should | Jersey font registry per team-season: digit style, outline or solid, colours | template | None | Number accuracy per font reported | Video → ID-04 |
| R-GT-01 | Shall | Each gate's unseen hold game comes from a different arena and, once available, a different source (YouTube vs B1G+) | game | None | Hold-game metadata shows both differences | Registry → gates |
| R-GT-02 | Shall | Robustness: each gate re-tested with 1% dropped frames, lower bitrate and ±20% brightness | metric points | None | Loss ≤ 2 points on every gate metric (proposal) | Gold-v1 → gates |
| R-GT-03 | Shall | Gate results reported separately per source tier (YouTube below 1080p, YouTube 1080p, B1G+) | metric | None | Every gate report has one row per tier in use | VI-01 → gates |
| R-GT-04 | Shall | A failed gate blocks the next one and starts failure analysis; a later failure traced to an earlier gate reopens it | rule | None | Phase log shows no gate started while an earlier one is open | RR → phase gates |
| R-GT-05 | Should | Sanity check on public basketball tracking sets (SportsMOT basketball, DeepSportRadar) under their research-only licenses | metric | Results never used for claims about MSU footage | Scores reported next to published baselines | Public sets → DT |

**Requirements (testable): highest-quality downloads (Aldemir, 18 Oct)**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VI-14 | Shall | Every available game downloaded at the best resolution and bitrate the source offers (up to 2160p), original file kept unchanged | px; Mb/s | Most college replays are 720p or 1080p; 4K only when uploaded in 4K | Downloaded format equals the best format the source lists | YouTube, B1G+ → VI-01 |
| R-VI-15 | Shall | Two-resolution processing: detection and tracking on a downscaled copy, jersey numbers, ball and pose on full-resolution crops; the downscale size chosen by gate metric per GPU-hour | px; metric per h | None | A test on one game compares at least 3 sizes and records the choice | VI-14, CS → DT, ID, BL |
| R-VI-16 | Shall | Video decoded on the GPU hardware decoder (AV1, VP9 or H.264) at >= 4x real time for 1080p60 (initial value, to calibrate); CPU decode only for unsupported codecs, logged. (rev. 18 Oct) | fps decoded | CPU decode only if the codec is unsupported, logged | Decode fps logged per run; >= 4x real time on the target GPU; 0 unlogged CPU fallbacks. | VI-14 → CS |

## Sync and events

The on-screen scoreboard is the bridge: reading its game clock ties every video frame to the official play-by-play.

**Scoreboard reading (every second of live play)**

- Game clock, shot clock, score, period, team fouls, timeouts left, possession arrow
- Cross-check against play-by-play; a mismatch is flagged

**Alignment**

- Video time ↔ game clock ↔ play-by-play events (shots, makes, misses, rebounds, turnovers, fouls, substitutions, timeouts)
- Lineups on the floor for both teams at every moment, from substitutions

**Possession segmentation**

- Start, end, outcome, points, length, shot clock at the end
- Type: half-court, transition, early offense, after timeout, sideline out of bounds, baseline out of bounds, after a make, after a defensive rebound, after a turnover, after free throws

**Chances inside a possession (your definition)**

- A possession ends only when the other team gains control; every offensive rebound or shot-clock reset starts a new chance inside it
- Per chance: chance number, shot-clock start (30 s or the reset value), time used, how it ended (shot, foul drawn, reset, turnover)
- Counted features: offensive rebounds so far in the possession, kick-outs after an offensive rebound, put-backs, second-chance points
- Testable questions: after the 2nd offensive rebound, is MSU's scoring chance higher or lower than on the first chance? Does a reset with under 10 s used change shot selection?

**Transition clock (your idea)**

- Seconds since the change of possession (rebound, steal, turnover), counted from the catch
- Time to cross half-court, time to first shot
- Numbers advantage each second: attackers ahead of the ball vs defenders back (2 on 1, 3 on 2, 4 on 3), using tracked plus frame-exit players
- Who started the break (for example Jeremy Fears Jr. securing the rebound) and who filled each lane
- Value of the break at each second: how the scoring chance changes as defenders get back

**Shot events from video**

- Shooter, location, shot type (catch-and-shoot, pull-up, layup, dunk, floater, post move), nearest defender distance, contest, assisted or not and by whom
- Check: video shot locations against ESPN shot coordinates

**Requirements (testable): sync, possessions, chances**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-SY-01 | Shall | Scoreboard fields (game clock, shot clock, score, period, team fouls, timeouts, arrow) read on every frame around value changes and at >= 2 fps otherwise; tenths read when the game clock is below 60 s (Rule 1-18.2); each field stores its change time and lag-model correction (R-SY-14); the "POSS" marker writes only to the arrow column, never to ball possession; gaps filled from clock\_map with status (observed, interpolated, unknown). (rev. 18 Oct) | s; points; counts | Score bug hidden: values carried and marked "carried" | Game clock exact >= 99%, shot clock exact >= 98%, other fields >= 99% of scorebug-visible readings (initial values, to calibrate); score = PBP at 100% of scoring events; game clock known (observed or interpolated) on 100% of live main-camera frames; a unit test proves POSS never writes to a possession column. | Video OCR → MD, SY-02 |
| R-SY-02 | Shall | Every PBP event mapped to a video time with an interval (start, end) and method; order within a second per R-SY-18 (ORD-03). (rev. 18 Oct) | s | Events during replays or cuts: nearest main-camera frame, flagged | 98% of 558 marked events within 1.0 s with the lower bound at 0.96, on the three core games and the source-tier replay (as gate G5); the median and the 95th percentile are reported. | SY-01, PBP → every event layer |
| R-SY-03 | Shall | Both lineups at every moment, from substitutions | 10 IDs | PBP substitution errors corrected by hand with source | Agrees with PBP minutes per player within 1 min per game | PBP → ID-03, CH |
| R-SY-04 | Shall | Possession table: start, end, outcome, points, length (s) and three label sets: tempo class (primary, early, half-court; from R-TR-09), start type (after make, after made last FT, after defensive rebound, after turnover, after held ball/arrow, period start) and multi-label situation flags (ATO with calling team, after media timeout, SLOB, BLOB, end\_of\_period\_35s = start with <= 35 s left, shot clock off). (rev. 18 Oct) | s; points; label | None | Possession points = final score in 100% of games; tempo and start type each >= 90% correct (proposal); every possession has >= 1 flag set or "none"; counts per flag per game reported. | MD-04 → value, prediction |
| R-SY-05 | Shall | Chance table: chance number, start cause, start shot clock (s), time used (s), end type from the R-DQ-06c terminal list (made shot, missed shot with defensive rebound, missed shot with offensive rebound, shot-clock reset by defensive foul or kicked ball, turnover, held ball, period end). (rev. 18 Oct) | count; s; label | None | Offensive rebounds per game = PBP; every chance has exactly one end type (0 exceptions); end types reconcile with R-DQ-06c. | MD-04, MD-06 → H3 |
| R-SY-06 | Shall | PBP-only possession and chance tables for every D-I game in scope, no video needed | rows | Games with broken PBP listed and skipped | Points reconcile with final scores for ≥ 99% of games | CBBD and hoopR NCAA engine (R-DS-06) → priors, H3, H4, H10, prediction baseline |
| R-SY-07 | Should | Video shot locations compared with ESPN shot coordinates | m | Games without ESPN coordinates skipped | Median difference ≤ 0.5 m (proposal) | CG, ESPN → shot quality |
| R-SY-11 | Shall | Every game-state change is one typed transition in state\_transitions (type from config/state\_machine.yaml, T00-T26 and subtypes (E1, 19 Oct), each with its rule reference and allowed from → to pairs). Each transition records the effective frame and order\_index within the frame, the observed frame per source (OCR, PBP, CV, so that scorebug lag is stored, not hidden), all four clocks, the trigger event, the sources that observed it, known\_at\_utc, and supersedes\_id for corrections. Rows are append-only. The analyst flow state (S0-S11; S4 split into primary transition, early offense and half-court, with source CV for the split) is a dimension of state\_segments, so per-frame flow\_state comes from the view. A disallowed transition is an invariant break. Replay frames never open a transition. (added 18 Oct; was N-SY-01) |  |  | 0 untyped transitions; every segment boundary references exactly one transition; disallowed transitions = 0 on gold-v1 or each explained in review; 0 transitions with an effective frame inside a replay; transition count per type reported per game; for each corrected transition the superseded row is still readable (count of superseded = count of corrections). | Lands in: new table state\_transitions; new config/state\_machine.yaml; state\_segments.dimension = flow\_state (view state\_frame.flow\_state) |
| R-SY-12 | Shall | Merged into R-SY-20: Every pull of PBP and of the official box score is stored as a version with a content hash; a diff (plays added, removed, changed; box stats re-credited with old and new value) is computed; downstream tables and published outputs that used a changed value are rebuilt and marked; the official box is re-pulled weekly for processed games. (added 18 Oct; was N-SY-02) |  |  | Re-pull with no change -> 0 rebuilt tables; an injected change -> only dependent tables rebuilt (test); 100% of box diffs logged; dependent outputs re-run within 7 days. | Lands in: new tables pbp\_versions (game\_id, source, pull\_id, sha256, n\_plays, n\_added, n\_removed, n\_changed, known\_at\_utc) and stat\_corrections (game\_id, player\_id, stat, old, new, seen\_utc, source) |
| R-SY-13 | Shall | Events in the same game-clock second carry an explicit order\_index and order\_source (canonical\_rule, video, inferred); the source position is kept as source\_order\_index. (added 18 Oct; was N-SY-03) |  |  | No two events share (game\_id, pass, period, game\_clock\_s, order\_index). | Lands in: events.order\_index, events.order\_source |
| R-SY-14 | Shall | Estimate scorebug lag per game and per field (score, game clock start/stop, shot clock reset, fouls, timeouts) from events whose true time is seen on video, and use lag-corrected times for state while keeping raw read times. (added 18 Oct; was N-SY-04) |  |  | >= 10 events per field per game; lag median and IQR in the run record; after correction the score-change time is within +/- 0.5 s of the ball-through-net frame on >= 95% of makes (raw lag 1.50-2.60 s measured); state uses corrected times on 100% of OCR-sourced changes. | Lands in: scoreboard\_ocr.read\_ts\_ms (raw); new view scorebug\_lag (game\_id, field, n, p50\_s, p90\_s, p95\_s); corrected \*\_time\_s columns |
| R-SY-15 | Shall | A clock or score correction (5-12, 2-9.13, review) produces a correction event with old value, new value and the affected window; only state segments inside the window are rebuilt. (added 18 Oct; was N-SY-05) |  |  | Louisville 4:06 → 4:07 produces exactly one correction and rebuilds only segments after it. K09 addition: the regenerated state\_frame after the correction equals a full rebuild (0 rows differ); the frame range reported as changed equals the symmetric difference of old and new segments. | Lands in: state\_corrections + state\_transitions (T18) |
| R-SY-16 | Shall | Substitution times from video: Each substitution's time is the dead ball in which the player checked in, read from video (players leaving and entering), replacing the PBP time when they differ; the difference is stored. (added 18 Oct; was N-SY-06) |  |  | Lineups agree with video on ≥ 98% of substitution stints on seven games (259 stints), shown with the lower bound at 0.95; every PBP-video difference > 0 s logged. | Lands in: substitutions.video\_time\_s, .pbp\_time\_s, .diff\_s |
| R-SY-17 | Shall | Store per team per game the possession count under every source definition in use (ours, FGA - ORB + TO + 0.475 x FTA, Torvik, CBBD, hoopR NCAA engine, Synergy-style chances), with each source's definition text, and report the differences. (added 18 Oct; was N-SY-07) |  |  | All definitions present for 100% of games with PBP; our count within +/- 2 of the formula estimate in >= 95% of games (proposal); every difference > 3 listed for review. | Lands in: New table possession\_counts (game\_id, team\_id, definition\_code, count, definition\_ref) or columns on team\_box. |

**Requirements (testable): shot-clock resets, added 18 Oct**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-SY-08 | Shall | Shot-clock reset and no-reset events read from the scoreboard: time, value before, value after (s) and cause from the full list in config/vocab/shot\_clock\_resets.yaml (41 causes, Rule 2-11 plus 5-10.3, 9-11, 2-11.8, 2-11.9; supersedes the 33-cause table in config/invariants.yaml), including no-reset stoppages. (rev. 18 Oct) | s; label | Shot clock off at the end of a period: no events | >= 98% of resets found; >= 95% causes correct (proposal); every stoppage with a live shot clock has a reset or no-reset row. | SY-01, PBP → MD-06, SY-05, H3 |
| R-SY-09 | Shall | Rule check per reset: the after-value must match the rulebook rule for its cause (e.g. offensive rebound after a miss that hits the ring: always 20 s, Rule 2-11.6.d.1); mismatches flagged | flag | Operator errors on the real clock are kept and flagged, not corrected | Every mismatch reviewed | P0.1 rules → DQ |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-SY-10 | Shall | Two-way check per game between our video events and PBP: every PBP event matched to a video event and every video event (shots, fouls, turnovers, rebounds, substitutions, timeouts) matched to PBP, with an agreement table | % matched per event type | Video gaps (replays, cuts) listed separately, not counted as misses | ≥ 98% of PBP shots, fouls and turnovers matched (proposal); every unmatched event goes to review | PBP, EV → VA, gates G4 to G7 |

**Requirements (testable): transition**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-TR-01 | Shall | Transition clock per frame: seconds since the transition start of R-TR-08; it ends at the end of R-TR-08. (rev. 18 Oct) | s | Ends at the first shot or when all 10 players are in the half-court | Start within ±0.2 s of gold in >= 95% of changes (proposal). | MD-02, BL → TR-03, value |
| R-TR-02 | Shall | Merged into R-TR-20: Time to cross half-court and time to first shot | s | None | Within ±0.2 s of gold in ≥ 95% (proposal) | TR-01 → pace, H11 |
| R-TR-03 | Shall | Numbers advantage every second: attackers level with or ahead of the ball vs defenders between the ball and the attacked rim, counting off-screen players by their DT-07 estimate | label (2v1, 3v2, 3v3 …) | Off-screen players with a "weak" estimate make the label "uncertain" | ≥ 90% of seconds correct on gold transition clips (proposal) | DT-05 to DT-07 → value, H11 |
| R-TR-04 | Shall | Break initiator and transition roles (ball-handler, rim runner, lane fillers left, middle and right, leak-out, trailer) with arrival times and speeds (from R-TR-15) | IDs; s; m/s | None | Fillers correct ≥ 90% of breaks (proposal) | DT, ID → chemistry, player cards |
| R-TR-05 | Shall | Merged into R-TR-09 (18 Oct): Transition class per possession: primary, early (secondary), half-court, from TR-01 thresholds | label | Thresholds start as proposals: primary = shot by 7 s, early = 7–14 s; calibrated on film | Class agrees with Aldemir's labels on ≥ 90% of 200 possessions | TR-01 → SY-04 types |
| R-TR-06 | Shall | Merged into R-TR-26 (18 Oct): Possession value per second of transition | expected points | None | Calibrated within ±0.05 points per bin (see VL) | VL → H11 |
| R-TR-07 | Should | Short-horizon forecast of each player's position 1 s and 2 s ahead, every second | m | Off-screen players use DT-07 | Median error ≤ 1.0 m at 1 s, ≤ 2.0 m at 2 s (proposal) | Tracking → defense reactions, live layer |

**Transition defined by game state (Aldemir, 18 Oct; supersedes the fixed 7 s and 14 s thresholds in R-TR-05)**

Transition is the stretch after a change of possession in which the defense is not yet back and matched up; the seconds are measured, but the state decides.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-TR-08 | Shall | Transition start: secure control after a defensive rebound, steal, live-ball turnover or blocked shot recovered; after a made basket only when the inbound is thrown before the defense is set. End: the first of a shot, a foul, a dead ball, or "defense set" = all 10 players in the half-court and every attacker with a defender within 2.0 m on the goal side for 1 s (proposal), or help-covered when that rule cannot be met against pack-line or zone help, or 12 s after the start; the reason is stored (config/movement\_grammar/transition.yaml) (rev. 18 Oct) | s; label | Off-screen players use their DT-07 estimate; "weak" estimates make the end time "uncertain" | Start and end within ±0.5 s of Aldemir's labels in >= 90% of 200 possessions (share initial value, to calibrate). | MD-02, DT, CG-07 → TR-03, H11 |
| R-TR-09 | Shall | Transition class from the state, not the clock: primary = shot or foul before 3 defenders are back; early (secondary) = after 3 are back but before the defense is set; half-court = after the defense is set | label | None | Agrees with Aldemir's labels ≥ 90% (proposal) | TR-08 → SY-04 types, VL |
| R-TR-10 | Shall | Seconds to defense set, per possession and per defender (who was last back) (rev. 18 Oct) | s | None | Equal to recomputation from R-TR-08 (0 differences); last-back defender correct in >= 90% of possessions vs gold (initial value, to calibrate). | TR-08 → DF-10, PL, players |

**Transition, the full concept (research 18 Oct; R-TR-08 to R-TR-10 above are only its core)**

The usual term is the transition game: everything that happens while the ball changes ends, in both directions, offense to defense and defense to offense. Analysts define it in different ways, so we store every definition side by side and compare.

| Who | Definition | Kind |
| --- | --- | --- |
| Synergy (play types) | The defense is not set; no time cutoff. Roles: ball-handler, leak-out, left or right wing, trailer | State |
| Hoop-Math | Any shot within 10 s of a defensive rebound, with the ball live the whole time | Clock, from PBP |
| FastScout | Any possession ending in the first 10 s of the shot clock, unless it follows a stoppage | Clock |
| Hudl InStat | A field-goal attempt within 4–8 s, before the defense can get into position | Clock + state |
| Coaching phases | Outlet, advance, primary break (numbers advantage), secondary break (trailer, drag screens), early offense, flow into the half-court; on defense: get back, stop the ball, protect the rim, match up or cross-match, recover | Phases |

Sources: [Nylon Calculus on Synergy play types](https://fansided.com/2017/09/08/nylon-calculus-understanding-synergy-play-type-data/), [Hoop-Math definition via MGoBlog](https://mgoblog.com/comment/1893716), [FastScout half-court vs transition](https://support.fastmodelsports.com/support/solutions/articles/9000236895), [Hudl InStat glossary](https://instatglossary.hudl.com/basketball/events/play-types/transitions/), [Coach's Clipboard transition offense](https://www.coachesclipboard.net/TransitionOffense.html). The full research is job D of the Claude Code prompt.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-TR-11 | Shall | Merged into R-TR-18 (18 Oct): Every possession labelled under each definition above in parallel: our state definition (R-TR-08), Synergy-style, Hoop-Math, FastScout, InStat | labels | Clock definitions computed from PBP too, for every D-I game | All five labels present; agreement matrix between definitions reported per game | TR-08, PBP → VA, OS |
| R-TR-12 | Shall | R-TR-12a: Time to get back per defender (s) and who stops the ball (ID). (split 18 Oct) | s; IDs; labels | Off-screen defenders via DT-07 | Each element >= 90% agreement with Aldemir's labels (proposal); times within ±0.5 s. | DT, DF-10 → VL, H11 |
| R-TR-12b | Shall | Rim protector, matchups found, cross-matches and recoveries (IDs, labels). (split 18 Oct) |  |  | Each element >= 90% agreement with Aldemir's labels (proposal); times within ±0.5 s. |  |
| R-TR-13 | Shall | Merged into R-TR-20 (18 Oct): Phase timestamps of every break: secure, outlet pass, half-court crossing, first paint touch, first shot; trailer arrival and drag screen when present; flow into a half-court set | s | Phases that do not happen are "none" | Within ±0.3 s of gold (proposal) | BL, DT, ST → VL, H11 |
| R-TR-14 | Shall | Merged into R-TR-23 (18 Oct): Pushing after made baskets and free throws: inbound time, first pass, half-court crossing (Izzo's push off makes and misses) | s | None | Recomputes from BL and DT | BL, DT → MSU identity, VL |
| R-TR-15 | Shall | Merged into R-TR-04: Transition roles per player: ball-handler, rim runner, lane-filling wings, leak-out, trailer | label | None | ≥ 85% agreement with gold (proposal) | DT, ID → players, CH |
| R-TR-16 | Shall | Opportunity vs choice: possessions where a numbers advantage existed at the secure moment, and whether the team pushed or pulled back (rev. 18 Oct) | count; % | None | Opportunity flag agrees with Aldemir's labels in >= 90% of 200 possessions (initial value, to calibrate). | TR-03 → coaches, H11 |
| R-TR-17 | Shall | Per game, transition share (%) and points per possession from PBP clock definitions compared with our state definition; a gap > 10 percentage points in share (initial value, to calibrate) goes to review. (rev. 18 Oct) | %; points | None | 100% of games have the comparison; 100% of gaps above the threshold have a review entry. | SY-06, TR-11 → VA |

**Transition research results (inbox 004, 18 Oct)**

Five outside definitions are now confirmed from opened pages: FastScout (possession ends in the first 10 s of the shot clock, not after a stoppage), Hoop-Math (first shot within 10 s after a steal, defensive rebound or opponent score; the "ball live the whole time" wording is not Hoop-Math's), Hudl InStat (shot within 4–8 s), Synergy via Nylon Calculus (defense not set, no time cutoff) and the NCAA stats manual (fast-break points before the offense or defense is set). No study detects fast breaks from tracking with accuracy checked against human labels, so our hand-label pilot will be the first. Full evidence: `docs/research/transition_full.md`.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-TR-18 | Shall | One flag per definition per possession and per chance, never merged: our state rule, Synergy-like, Cleaning the Glass (play-by-play and Pro), Hoop-Math, FastScout (shot-clock and elapsed versions), InStat (4–8 s and 0–8 s), NCAA fast-break points, FIBA 8 s, NBA-style 6 s (labelled analyst proxy), VU Hoops 10 s, research windows (5, 6, 7, 8, 10 s) | flags | Clock rules use thresholds for the shot-clock era of each game (35 s to 2014-15, 30 s after) | Every possession carries every flag | TR-08, SY-06 → VA, OS |
| R-TR-19 | Shall | Stoppage-event log per possession (substitution, foul, timeout, out of bounds, review, injury), needed by the FastScout rule | events | None | Matches PBP stoppages | PBP, EV → TR-18 |
| R-TR-20 | Shall | Phase timestamps as elapsed time and as shot-clock reading: start, outlet catch, half-court crossing, scoring zone, inside the arc, paint touch, numbers advantage start and end, first action, first shot, pull-back, first half-court action, defense set (our rule and a CTG-like rule) (rev. 18 Oct) | s | Phases that do not happen are "none" | Each phase time within ±0.3 s of gold in >= 90% of breaks (share initial value, to calibrate). | BL, DT → VL, H11 |
| R-TR-21 | Shall | Start anchors stored side by side for made baskets and made free throws: ball through the net (play-by-play anchor), inbound release, inbound catch; comparisons with play-by-play use the ball-through-the-net anchor | s | None | All three present after every make | BL, SY-02 → TR-17 |
| R-TR-22 | Shall | Numbers state 10 times a second (attackers ahead, level, behind; defenders back, level, behind) at margins of 0.5, 1.0 and 1.5 m; reports use 1.0 m until the label-flip rates are known | counts | Off-screen players via DT-07 | Flip rate between margins reported per game | DT → TR-03, H11 |
| R-TR-23 | Shall | Pushes after made baskets and made free throws reported separately, with a push\_endgame\_60s flag (possession starting with ≤ 60 s left); reports exclude end-of-period possessions by default, because intentional-foul endgames inflate push rates | s; %; flag | None | Flag present on every push record | TR-14 → MSU identity, H11 |
| R-TR-24 | Shall | Passed-up breaks: the opportunity rule that fired, the reason (slow crossing, handler stalled (named held ball until transition 0.1.5; not the rules tie-up of R-EV-30), pull-back with an advantage, ignored runner, reset, stalled push), and a category: declined, denied, failed or stopped by a foul; context codes (fatigue, fouls, game state, press) so a pull-back is never counted as "declined" by default | label | None | Every opportunity has an outcome | TR-16 → coaches, H11 |
| R-TR-25 | Shall | Breaks stopped by a foul: time, ball position, fouler's distance to the ball, whether a clear path existed; take-foul candidates counted per team per game (rev. 18 Oct) | s; m; count | None | 100% of foul-stopped breaks link to a PBP foul; clear-path flag agrees with gold in >= 90% (initial value, to calibrate). | RF-03, TR → VL-10 |
| R-TR-26 | Shall | Value of each break state (numbers class, ball zone, seconds since start, start type, handler speed), shrunk toward start-type priors; every passed-up break carries the value at stake, and a pull-back with no value at stake is never called a mistake | points | None | Calibrated as R-VL-01 | VL-01 → TR-24 |
| R-TR-27 | Shall | Per-game agreement table between tracking and play-by-play for every clock definition: counts, percent agreement and Cohen's kappa; fast-break points under the NCAA and FIBA rules vs the official box | %; kappa; points | None | Table present per game | TR-18, SY-06 → VA |
| R-TR-28 | Should | "Run-out" kept only as a coach-tagged label, since no source defines it | label | None | Never computed automatically | HR → ST |

## Event taxonomy: everything we count

Every event is stored separately, with its time, the players involved, their positions in metres, and the value before and after it, so no event hides inside another.

**Passing**

- Pass type: chest, bounce, overhead, lob, skip, kick-out, outlet, entry, post entry, handoff, tap pass
- Pass chain position: assist, the pass before the assist (hockey assist, e.g. Jeremy Fears Jr.'s pass two passes before a score), third pass back, screen assist
- Potential assist: a pass that led to a missed shot
- Pass speed (m/s), distance (m), angle change (degrees), lane openness, receiver's first action (shoot, drive, pass, hold)
- Deflected, intercepted, thrown away

**Ball-handling**

- Dribble count per touch, hand used, dribble type (crossover, between the legs, behind the back, hesitation, spin, retreat)
- Touch time (s) from catch to release, touches per possession
- Drives: start point, direction (baseline or middle, left or right), depth reached (r at the end), result

**Shooting**

- Shot type: catch-and-shoot, pull-up, step-back, floater, layup (hand used), dunk, hook, tip-in, put-back, free throw
- Bank shot vs direct (your question): tracked as its own attribute and tested; kept or dropped by the data
- Release point (r, θ), contest distance, shot clock left, dribbles before, touch time before
- Result: make, miss (front rim, back rim, air ball), blocked, fouled, and-one

**Rebounding**

- Offensive or defensive, contested or not, tip-out, tip-in, team rebound, long vs short (distance from rim)
- Box-outs made and lost, crashers per team, who leaked out

**Defensive events**

- Steals, deflections, blocks (kept in play or out), charges drawn, loose balls recovered, forced turnovers, contests

**Turnovers**

- Bad pass, lost ball, travel, double dribble, offensive foul, shot-clock violation, 5-second closely guarded, 10-second backcourt, 3-second lane, out of bounds, carry

**Fouls and referee calls**

- Foul class from config/vocab/fouls.yaml (2026-27: personal common, player-control, team-control, double, simultaneous, multiple, Flagrant 1, Flagrant 2, Class A and Class B technicals, administrative and contact dead-ball technicals; no "intentional"); shooting, non-shooting and and-one are context flags (R-RF-03)
- Who fouled whom, where (r, θ), shot clock, team-foul count, bonus or double bonus, free throws awarded
- Fouls drawn per player, and what follows: does MSU score more on the possession after drawing a foul?
- Referee detection: whistle from audio, referee signal from pose (foul, travel, 3-point attempt, timeout, jump ball), referee positions (lead, trail, centre)
- Calls matched to the play-by-play; disagreements flagged
- Crew tendencies: foul rate, home-away split, call types per referee
- Video reviews, held balls and possession-arrow use

**Stoppages**

- Timeouts (who called, when, score run before), media timeouts, substitutions (who for whom), injuries, end of period

**Sequence features built from events**

- What happened on the previous possession (score, foul drawn, turnover, offensive rebound) and its effect on the next one
- Runs: points in the last 2, 4 and 6 minutes for each team
- After a timeout: first set called, its outcome

**Requirements (testable): events**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-EV-01 | Shall | Every event is its own row: type, video time, game clock, shot clock, players involved, their r and θ, value before and after | row | None | Schema check on 100% of rows; no event stored only inside another | All trackers → VL, HY |
| R-EV-02 | Shall | Pass events: type (11 listed above), speed, distance, angle change, lane openness, receiver's first action | label; m/s; m; degrees | Passes hidden by a cut: start and end only, type "unseen" | Pass recall ≥ 95%; type correct ≥ 85% on gold-v1 (proposal) | BL-04, CG-07 → VL, CH passing networks |
| R-EV-03 | Shall | Potential assist = completed pass whose receiver attempts a field goal or draws a shooting foul with ≤ 1 dribble and ≤ 2.0 s after the catch \[H, to calibrate\]. Hockey assist as already defined. (rev. 18 Oct) | label | Official assists stay as PBP records them; our video assist is a separate field and the disagreement rate is reported | rule recomputes from passes and shots on 100% of rows. | EV-02, PBP → H5, VL credit |
| R-EV-04 | Shall | Touch record: touch time, dribbles, hand, touches per possession | s; count; label | None | Touch time within ±0.2 s in ≥ 90% (proposal) | BL → CO latency, player cards |
| R-EV-05 | Should | Dribble type (crossover, between the legs, behind the back, hesitation, spin, retreat) | label | Under readable size: "unresolved" | ≥ 75% on 300 labelled dribble moves (proposal) | Pose, ball → player cards |
| R-EV-06 | Shall | Drive: start point, direction (baseline or middle, left or right), depth reached (m), result; a drive is a dribble move gaining >= 3 m toward the rim (proposal); defender reaction = at drive start and at paint arrival the first help defender (ID), help arrival time (s), help distance (m), the kick-out target and its nearest-defender distance at the catch (m). (rev. 18 Oct) | m; degrees; label | None | Drives found >= 90% and direction correct >= 95% (proposal); help fields filled on >= 80% of drives with >= 8 players mapped. | DT, BL → VL, DF help |
| R-EV-07 | Shall | Each shot stores release r (m) and theta (degrees); shot family (catch-and-shoot = 0 dribbles and touch <= 2.0 s; pull-up = >= 1 dribble; post-up; putback <= 2.0 s after an offensive rebound; transition flag per R-TR-09); shot type, footwork and hand as named in R-EV-31 (the fixed list replaces the coach and broadcast vocabulary; bank becomes an attribute); dribbles and touch time (s); nearest defender distance (m) and angle (degrees; in front = within +/- 45 degrees of the shooter-rim line) at catch and release; second-nearest defender distance; closing speed of the nearest defender over the 0.5 s before release (m/s); shooter speed and heading at gather; shot and game clock; result incl. rim outcome; assisted flag and assister from PBP. (rev. 18 Oct) | m; degrees; m/s; s | None | All fields on >= 90% of shots with shooter and nearest defender mapped (sigma <= 0.5 m); contest fields are "unknown" when the shooter or nearest defender is not mapped with sigma <= 0.5 m at release, never imputed; unknown share per game in the run record (%); models use an explicit unknown level; shot type, footwork and hand: accuracy by R-EV-32 (the 85% against coach labels is replaced: coach labels are an MSU staff item, excluded for now); assisted flag = PBP on 100% of made FGs. | BL, CG → shot quality, H9 |
| R-EV-08 | Shall | For every missed try: positions of all 10 players at release and at rim contact, ball landing point (r, θ) when visible, box-outs, and who secured it; enough to compute positioning, hustle and conversion \[L4\]. (rev. 18 Oct) | label; m; count | Team rebounds kept as PBP records them | fields filled on ≥ 80% of rebounds where ≥ 8 players are on camera. | DT, BL → H3, VL |
| R-EV-09 | Shall | Defensive events: steals, deflections, blocks (kept in or out), charges drawn, loose balls, contests | label | Deflections are not in PBP: tested on gold only | Steals and blocks equal PBP; deflections ≥ 80% recall on gold (proposal) | DT, BL → DF, VL |
| R-EV-10 | Shall | Turnover type per turnover from config/vocab/violations\_turnovers.yaml, mapping 1:1 to the 2026-27 violations and PBP codes, adding backcourt over-and-back (9-12) and elbows (9-13) to the 11 listed. (rev. 18 Oct) | label | PBP type wins when both exist | Count = PBP; type = PBP where coded; 0 PBP turnover codes without a mapping. | PBP, video → VL |
| R-EV-11 | Shall | Stoppages: timeouts (caller, clock, score run before), media timeouts, substitutions, injuries, end of period | label; s; points | None | Equal to PBP | PBP → CH coaches, PL recovery |
| R-EV-12 | Shall | Event chain: ordered list of events inside each chance, linked by IDs | ordered IDs | None | Every event belongs to exactly one chance or to a dead-ball stretch | EV rows → VL credit, H5 |
| R-EV-13 | Shall | Sequence features: previous possession result; net points over the last 120, 240 and 360 s of game clock as numeric features (not called runs); run flags only from the R-MD-17 definitions; first set after a timeout. (rev. 18 Oct) | points; label | First possession of a period: previous = none | One run vocabulary in config; features recompute from score\_events (0 differences). | EV → H4, PR |
| R-EV-17 | Should | Throw-in violations stored by article (5-second, spot, stepping on court, carrying onto court, defender breaking the plane) with the team and time. (added 18 Oct; was N-EV-01) |  |  | Article present on 100% of PBP throw-in violations; defender plane breaks seen on video stored with the defender ID. | Lands in: turnovers.turnover\_type add throw\_in\_violation; restarts.violation\_code uses 9-4 article strings. |
| R-EV-18 | Shall | Every throw-in with a visible release creates a passes row flagged as a throw-in and linked to its restart, with whether the thrower was guarded within 1.83 m. (added 18 Oct; was N-EV-02) |  |  | 100% of throw-ins with a visible release have exactly one is\_throw\_in pass; thrower equals restarts.thrower\_player\_id on 100%. | Lands in: passes.is\_throw\_in; passes.restart\_id; passes.defender\_on\_thrower |
| R-EV-19 | Should | Each field-goal attempt stores the closest defender's contest form from pose: hand up, contesting hand, minimum hand-to-ball distance (m), hand height relative to the ball (m), contest angle (degrees), vision interference, airborne, arrival time (s) and a contest class (none, late, soft, tight, smothered, block attempt) with distance bins 0-0.6 / 0.6-1.2 / 1.2-1.83 / > 1.83 m stored continuously (K22). (added 18 Oct; was N-EV-03) |  |  | Hand-up correct >= 85% on 300 labelled shots; hand-to-ball within 0.30 m median where both are visible in 3-D; class agreement >= 80%; image-scaled rows flagged and reported separately (proposal). | Lands in: shots.contest\_hand\_up; shots.contest\_hand\_side; shots.hand\_to\_ball\_m; shots.hand\_height\_rel\_ball\_m; shots.contest\_angle\_deg; shots.vision\_interference; shots.contest\_airborne; shots.contest\_arrival\_s; shots.contest\_class; shots.contest\_geometry\_basis |
| R-EV-20 | Should | Every missed-shot rebound stores the landing point (r in m, theta in degrees), the count of each team's players holding inside position at release (box\_out\_position of config/named\_spots.yaml: within 1.0 m of the man, within 0.5 m of the man-to-rim segment, closer to the rim) and the rebounder's distance at release. (added 18 Oct; was N-EV-04) |  |  | Recomputes from the shot\_release snapshot; landing point within 0.50 m on 100 labelled misses (proposal). | Lands in: rebounds.landing\_r\_m; rebounds.landing\_theta\_deg; rebounds.n\_inside\_off; rebounds.n\_inside\_def; rebounds.rebounder\_dist\_at\_release\_m |
| R-EV-21 | Shall | Runs are stored as rows under each R-MD-17 definition (unanswered, broadcast a-b, register net >= 8 in 120 s of game clock), with start and end score events, points for and against, timeouts during, the event that ended the run (called timeout and which team, media timeout, opponent score, foul, period end), possessions and game-clock seconds from start to stop, and what changed at the stop (lineup, scheme, set) linked to substitutions and scheme\_changes. (added 18 Oct; was N-EV-05) |  |  | Every run has exactly one end row; recomputes from score\_events and events (0 differences); changes link to scheme\_changes and substitutions where present. | Lands in: new table runs (run\_id, definition, start\_s, end\_s, for\_pts, against\_pts, ended\_by, changes) |
| R-EV-22 | Should | Record jump-ball violations (who, which article) and re-jumps on every jump ball. (added 18 Oct; was N-EV-06) |  |  | Every jump ball has violation = none or a 9-8 article; re-jumps stored as kind = rejump; 100% agreement with PBP where PBP logs the violation. | Lands in: New column jump\_balls.violation\_code (Rule 9-8 article or none). |
| R-EV-23 | Should | The dribble-move vocabulary adds in-and-out, push, pound, snatch-back and half spin, each with the measured signature in the action vocabulary. (added 18 Oct; was N-EV-07) |  |  | >= 75% correct on 300 labelled moves including >= 30 of each new class (as R-EV-05). | Lands in: see docs/data/gap\_closures\_round2.md |
| R-EV-24 | Should | Fake events (shot fake, jump fake, pass fake, jab step, rocker step, head/shoulder fake) are detected with the measured signatures in the action vocabulary and stored with touch, player, time and direction. (added 18 Oct; was N-EV-08) |  |  | Recall >= 80% and precision >= 80% on 200 labelled fakes, per kind with >= 30 examples (proposal); head/shoulder fakes reported separately. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-EV-25 | Should | Each fake stores the on-ball defender's reaction (left feet, rose, shifted, closed out, none), its latency (s), the next action within 1.5 s and the value change after 1.0 s. (added 18 Oct; was N-EV-09) |  |  | Reaction class correct >= 80% on 200 labelled fakes; latency within +/- 2 frames; value change recomputes from possession\_value. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-EV-26 | Should | Each pass stores hands, delivery (from hold, off the dribble, one-touch), release height (m) and a torso-based no-look flag (angle > 60 degrees), without face keypoints. (added 18 Oct; was N-EV-10) |  |  | >= 80% correct on 300 labelled passes where the passer is at readable size (R-ID-05); release height within 0.20 m once R-CG-11 passes. | Lands in: passes.hands; passes.delivery; passes.release\_height\_m; passes.torso\_to\_pass\_angle\_deg; passes.no\_look\_torso |
| R-EV-27 | Should | Each layup or dunk attempt stores a finish subtype (standard, reverse, finger roll, scoop, up-and-under, power two-foot, runner, tip, one/two-hand dunk, alley-oop; Euro step and hop step are footwork values of R-EV-31) from the measured signatures. (added 18 Oct; was N-EV-11) |  |  | >= 75% correct on 300 labelled finishes, >= 20 per class where available (proposal). | Lands in: shots.finish\_subtype |
| R-EV-28 | Should | Each jump shot stores the shooter's footwork class from the measured foot-contact order, body rotation and release-time pelvis velocity. (added 18 Oct; was N-EV-12) |  |  | >= 75% correct on 300 labelled jumpers (proposal); step\_back agrees with shots.shot\_type\_code = step\_back on >= 95%. | Lands in: shots.footwork |
| R-EV-29 | Should | Hustle events: Per player per game: deflections, loose balls recovered, charges drawn, contested rebounds, box-outs, screen assists, with each event linked to video, under named definitions (ours, and the NBA hustle-stats definitions as a labelled reference, unverified). (added 18 Oct; was N-EV-13) |  |  | Counts recompute from event rows; ≥ 85% agreement with labels on 100 events per type (proposal). | Lands in: hustle\_events |
| R-EV-30 | Shall | Turnover, steal and rebound attribution: live-ball turnovers follow the official stat rule; a steal is credited by default (OD-3); a muffed pass is charged to the receiver (OD-4); a pass-forced turnover is charged to the passer only when PBP or a labeller flags it (OD-5); a scramble touch less than 1.5 s after a rim visit is not control (OD-1); rim-visit radius 0.75 m until MSU ball-height data exists (OD-2); deflector and recoverer are both stored; a held ball (NCAA Rule 6-4 tie-up) with player control before the whistle and the arrow to the other team is a dead-ball turnover charged to that player with the steal to the tying defender; the arrow to the offence, or no control before the whistle, is no turnover; when tracking misses the tie-up the whistle is taken from play-by-play and only the control before it is asked, and a case tracking cannot settle is reported as unresolved, never dropped as "not a turnover" (rule TO-H1 of 23 Oct, TO-H1b of 11 Nov); labels follow the final ruling after reviews (decisions 23-25 Oct). | label | Replay footage is never labelled | Turnovers and steals equal PBP on processed games; each disagreement lists the rule that decided it. | Movement grammar (ball\_actions.yaml) → EV-09, EV-10, VL-11 |
| R-EV-31 | Shall | Every shot has exactly one name made of three one-of labels: type, footwork and hand (for example "euro-step reverse layup, left"). Type says how the ball is created and released. Footwork says how the feet arrive at the take-off. Hand says which hand releases. Euro-step, hop and step-through are footwork, not types. Type is the first row of a fixed decision order whose test passes: free throw, alley-oop, tip-in, putback, dunk, hook (jump hook, running hook, post hook), reverse layup, finger roll, scoop, layup, floater or runner, turnaround, fadeaway, step-back, side-step, pull-up, catch-and-shoot, held jumper, unknown. Footwork has 10 values (airborne, euro-step, step-through, drop step, spin, hop, one-two, set feet, stride, unresolved); hand is left, right, both or unknown. Attributes keep what the order hides (off the dribble, fade, rotation, bank). Each type has a definition a camera can check, from pose, ball and track signals at named moments (gather, dip, set point, take-off, release, apex, landing, rim frame). A shot whose signals are missing or contradict each other is unknown with the reason, never forced into a class. Thresholds already in config/vocab/actions\_extra.yaml are referenced, not restated. (Aldemir, 4 Dec 2026: recognise shot types like in 2K) | label (three per shot) | Finger roll, scoop, one or two hands on a dunk, and the hand need 1080p or a close-up (open question ST-Q4); tip-in against putback and hop against one-two need 59.94. Where these are not met the shot is layup with hand unknown. | Accuracy per R-EV-32. Every shot row has one type, one footwork value and one hand value or unknown; 0 shots with two types. | config/movement\_grammar/shot\_types.yaml → R-EV-07, R-PC-26, fingerprint |
| R-EV-32 | Shall | Two levels of shot type. Level 1 comes from the play-by-play feed and costs nothing: five core types (free throw, jump shot, layup, dunk, tip) on every held shot row, and thirteen detail values in games with the long text form (pull-up, step-back, turnaround, floating, hook, plain jump shot, driving layup, plain layup, alley-oop dunk, plain dunk, tip-in layup, tip-in dunk, free throw). The feed is the label of record for level 1; where a classifier and the feed disagree the clip goes to a review queue, which also measures the feed's own error. A detail word is a positive hint only: a plain value means the scorer added no word. Level 2 comes from video: the three labels of R-EV-31. Weak labels from the long text pre-train and find candidates, never truth. Level 2 is trained and tuned on development games and scored on held-out games against labels Aldemir confirmed (about 400 clips, 20 or more per type). A type that misses its target is shown as unknown or with its real interval, and its shots keep their level-1 label. | label; share | Putback is not derived at level 1 (the source keeps no order of rows inside a clock second). The scorer software also has fadeaway, reverse layup and euro step; the held text never uses them, so they have no weak label. | Level 1 (tier 99): the share of held-out shot rows whose predicted core type equals the feed's has its lower end at or above 0.99, games as the unit; all 29 distinct feed descriptions map to a type (0 unmapped). Level 2 (tier 95): agreement of type, of footwork and of hand with Aldemir's labels, each with its lower end at or above 0.95, per type and overall. The 75% on 300 labelled finishes of R-EV-27 is a first checkpoint, not the target. | config/movement\_grammar/shot\_types.yaml → R-EV-31, R-EV-27 |

**Requirements (testable): tip-off and timeouts, added 18 Oct**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-EV-14 | Shall | Opening jump ball (and overtime jump balls): both jumpers, their heights, tip winner, tip direction, first-possession team, resulting arrow direction | IDs; cm; label | Tip not shown on broadcast: winner and possession from PBP | Winner and first possession equal PBP in 100% of games | PBP, video → H22, MD-12 |
| R-EV-15 | Shall | R-EV-15a: Timeout record: caller, type, game and shot clock (s), ball state, score run in the prior 120 s, lineup changes. (split 18 Oct) | labels; s; points | None | 100% of PBP timeouts recorded, fields equal PBP where coded. | PBP, ST, DF → H23, CC-02 |
| R-EV-15b | Shall | Post-timeout outcome: set called, points on next possession, defensive scheme change. (split 18 Oct) |  |  | set and scheme labels agree with gold >= 85% (initial value, to calibrate). |  |

**Rule changes 2025-26 and 2026-27 that create new events (from `docs/rules/2025-26PRMBB_RulesChanges.pdf`)**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-EV-16 | Shall | Coach's challenge record per Rule 11-4 and 2-9.19: challenging coach, challengeable type (out of bounds at any time; basket interference or goaltending and secondary-defender restricted-area calls only before the last 2:00 of regulation, 11-4.1.a-c), timeout used (30 s or full), review duration (s), outcome (stands or overturned), timeout charged or retained, second challenge earned; officials' own reviews (11-2, 11-3) logged separately in R-RF-07 with trigger and duration. (rev. 18 Oct) | label; s | Last 2 min and overtime: officials review without a challenge | Every challenge in PBP or on the broadcast has a row (100%); fields equal PBP where coded; duration within +/- 2 s of video when visible; every record passes the challenge invariant (R-IV-29). | Rules, PBP → CC, EV-15 |
| R-DT-19 | Shall | Throw-in spot after fouls and violations in the frontcourt: below the free-throw line extended → nearest spot under the basket; above it → the 28 ft (8.53 m) mark (rule 7-3.2.b) (with "the 8.53 m mark (28 ft in the rules)" so the stored unit is metric.) (rev. 18 Oct) | label; m | None | >= 95% (proposal). | Rules, DT-14 → BLOB and SLOB sets |
| R-AU-04 | Should | Arena music and noise during dead balls (now allowed by rule) flagged, so crowd-loudness measures are not mistaken for crowd reaction (rev. 18 Oct) | flag | None | On 100 labelled dead-ball stretches, flag precision and recall >= 90% (initial value, to calibrate). | Rules, AU-03 → C30, C69 |

**Requirements (testable): referees, whistles, fouls**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-RF-01 | Shall | Whistle times from audio | s | Crowd noise masking a whistle: event time taken from PBP sync, flagged | Recall ≥ 95%, precision ≥ 90%, onset within 0.1 s of hand labels on 90% (proposal); onsets anchor the clock map (from R-MM-03) | Audio → RF-02, MD-02 dead state |
| R-RF-02 | Shall | Each whistle linked to its PBP event (foul, violation, timeout, out of bounds) or marked "no PBP match" | link | None | ≥ 95% of whistles linked (proposal) | RF-01, SY-02 → EV |
| R-RF-03 | Shall | Foul record with class from config/vocab/fouls.yaml (2026-27 classes: personal common, player-control, team-control, double, simultaneous, multiple, Flagrant 1, Flagrant 2, Class A, Class B, administrative and contact dead-ball technicals; no "intentional": legacy labels map per legacy\_label\_map, deliberate end-game fouls = common + is\_end\_game\_deliberate or Flagrant 1 away from the ball, 4-15.2.c.1.d); shooting / non-shooting and and-one as context flags; fouler, fouled, location r (m) and theta (degrees), shot clock, team-foul count and whether the foul put the opponent in the bonus or double bonus; free throws awarded. (rev. 18 Oct) | label; m; degrees | None | 100% of fouls carry a class from the config list (0 outside it); type and players equal PBP where coded; bonus-trigger flag recomputes from team fouls (0 differences). | PBP, DT → H4, VL value of fouls |
| R-RF-04 | Should | Referee signal from pose: foul, travel, 3-point attempt, timeout, jump ball, block or charge | label | Signals off camera: "unseen" | ≥ 80% on 300 labelled signals (proposal) | Pose → RF-02 cross-check |
| R-RF-05 | Should | Which referee made each call, when visible | role, name | Not visible: "unknown" | ≥ 85% on 200 labelled calls (proposal) | DT-12, FD-08 → RF-06 |
| R-RF-06 | Shall | Crew and per-official tendency tables as of each game date, pace-adjusted: fouls per 100 possessions, FTA per FGA, home-away foul split, call-type mix, reviews per game; each shrunk toward the D-I mean weighted by games worked, with n games and interval. (rev. 18 Oct) | rate; % | Referees with < 20 games: shrunk toward the league mean | Posterior recomputes from stored counts (0 differences); every published value shows n games and interval; values with n < 10 games flagged. | FD-08, SY-06 → CX, totals markets |
| R-RF-07 | Shall | Video reviews (type, trigger, duration s, outcome) logged per game; held balls and arrow uses are covered by R-MD-12 and R-EV-14. (rev. 18 Oct) | event | None | Review log equals PBP/broadcast list for 100% of games. | PBP → EV |
| R-RF-08 | Shall | Every block or charge call stores the defender's feet position relative to the restricted-area arc (inside, on, outside; distance in m), whether he was a secondary defender, his time set before contact (s) and the call. (added 18 Oct; was N-RF-01) |  |  | RA status from tracking with arc distance error <= 0.15 m on 35 labelled calls from seven games, reported with their interval (proposal); call equals PBP on 100% of PBP-coded charges. | Lands in: fouls.foul\_subtype add blocking; new columns fouls.defender\_ra\_dist\_m (m), fouls.secondary\_defender (bool), fouls.defender\_set\_time\_s (s). |
| R-RF-09 | Should | Foul subtype vocabulary includes multiple, false double and false multiple fouls, linked to their free-throw sequences. (added 18 Oct; was N-RF-02) |  |  | Subtype present on every such foul; free-throw attempts per sequence equal the award table on 100% of cases. | Lands in: fouls.foul\_subtype add multiple, false\_double, false\_multiple. |
| R-RF-10 | Should | fouls rows distinguish administrative technicals with the 10-2 article that applied. (added 18 Oct; was N-RF-03) |  |  | foul\_subtype = administrative\_technical with a 10-2 article on 100% of such fouls; FT count equals the award table. | Lands in: fouls.foul\_subtype add administrative\_technical; new column fouls.rule\_article. |
| R-RF-11 | Shall | Every foul stores its contact mechanism from the Appendix VIII foul-signal list (holding, pushing, hand-check, illegal use of hands, blocking, player/team control, tripping, hit to head, excessive contact, chucking, pinning a defender, dislodging with knee or lower body, vertical-cylinder violation, landing space, illegal screen), from the official's signal or video, with source. (added 18 Oct; was N-RF-04) |  |  | Mechanism present (or unseen) on 100% of fouls; agrees with labelled gold on >= 80% of 300 fouls (proposal). | Lands in: New column fouls.contact\_type (enum from App. VIII); official\_positions.signal\_pose enum extended to App. VIII. |
| R-RF-12 | Should | Signal vocabulary covers every Appendix VIII signal (start/stop clock, timeouts, every violation and foul signal, shot-clock reset, no score, tipped ball, counts, 3-point attempt and success, free-throw counts, replay, challenge, flopping). (added 18 Oct; was N-RF-05) |  |  | Every App. VIII signal has a code; signal recognition >= 80% on 300 labelled signals (as R-RF-04); unseen signals coded unseen. | Lands in: official\_positions.signal\_pose enum := App. VIII list (config/vocabulary\_map.yaml section signals). |
| R-RF-13 | Should | Record fighting incidents and the suspensions that follow (player, games suspended, games served) in the player availability log. Private labels, never published (D22, 19 Oct). (added 18 Oct; was N-RF-06) |  |  | Every PBP or public fighting report has a row; availability.status = out with reason suspension for each suspended game. | Lands in: availability.status add suspended; events.event\_family value fight. |
| R-RF-14 | Should | Record flopping warnings and technicals, and label suspected flops on review (player, time, contact seen yes/no). Private labels, never published (D22, 19 Oct). (added 18 Oct; was N-RF-07) |  |  | All PBP-logged flop technicals present; suspected flops reviewed with kappa >= 0.6 between labellers (proposal). | Lands in: fouls.foul\_subtype add flop\_technical; new event family flop\_warning. |
| R-RF-15 | Should | Merged into R-DT-12: Detect each officials' rotation and post-foul switch as an event (time, officials involved, from and to roles). (added 18 Oct; was N-RF-08) |  |  | >= 85% of rotations found within +/- 1.0 s on 100 labelled rotations (proposal). | Lands in: New event family official\_rotation in events, from official\_positions role changes. |
| R-RF-16 | Should | Each call stores the calling official's distance to the contact point (m), his angle to the play (degrees) and whether the play was in his primary coverage area by the crew's positions. (added 18 Oct; was N-RF-09) |  |  | Distance from tracking within 0.5 m of gold on 100 calls; primary-area flag agrees with a referee-expert label on >= 80% (proposal). | Lands in: New columns fouls.official\_dist\_m (m), fouls.official\_angle\_deg (degrees), fouls.in\_primary\_area (bool). |
| R-RF-17 | Should | Record the start of each official's visible count (throw-in, closely guarded, backcourt) from the signal or from the rule trigger, so counts can be compared with our own clocks. (added 18 Oct; was N-RF-10) |  |  | Count start within +/- 0.3 s of a hand label on >= 80% of 100 labelled counts (proposal). | Lands in: New column official\_positions.count\_active (enum none, five, ten). |
| R-RF-18 | Should | Official profile snapshots hold games worked this season and in total, seasons seen, conferences worked and postseason games, as of each game date, from D-I PBP officials lists. (added 18 Oct; was N-RF-11) |  |  | Recomputes from game\_officials; leakage test shows 0 games on or after the as-of date counted; values equal a hand count for 5 officials. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-RF-19 | Shall | Whistle latency: For each whistle with a visible contact or violation frame, the time from that frame to the whistle (from audio, R-RF-01) and to the official's signal (pose), with the calling official's role. (added 18 Oct; was N-RF-12) |  |  | Latency within ±0.1 s of a hand label on 100 calls; distribution per crew per game. | Lands in: fouls.contact\_frame, .whistle\_latency\_s, .signal\_latency\_s |
| R-RF-20 | Should | Calls by official role and area: Per crew and per official, calls split by the caller's role (lead, trail, centre) and by court area (r, θ sectors), as of date, with n. (added 18 Oct; was N-RF-13) |  |  | Recomputes from fouls and official\_positions; values with n < 30 calls flagged. | Lands in: official\_call\_map |
| R-RF-21 | Should | Unwhistled contact candidates (review only): Flag plays with contact-like signatures (two opponents within 0.3 m with an abrupt deceleration ≥ 3 m/s² of the ball handler or shooter, proposal) and no whistle within 1.0 s; they enter the review queue only and are never published as "missed calls"; a reviewer labels contact seen yes or no. (added 18 Oct; was N-RF-14) |  |  | Flags reviewed with a label; published outputs contain 0 "missed call" claims (lint). | Lands in: contact\_candidates (review-only, private) |

## Actions and playbook recognition

College teams run a limited book of sets, so the system recognizes a play by matching tracked movement against written templates, then learns each team's own versions from your corrections.

**Actions (the building blocks)**

- On-ball: pick-and-roll, pick-and-pop, slip, re-screen, ghost screen, dribble handoff, keep fake
- Off-ball screens: down, flare, back, cross, stagger, pin-down, elevator, hammer
- Cuts: backdoor, basket, Iverson, curl, flare, shallow, UCLA, zipper
- Ball movement: entry pass, post entry, skip pass, kick-out, swing, extra pass
- Drives: left or right, baseline or middle, and the defender's reaction
- Big-man actions: post-up, seal, short roll, dive, lift, drift, dunker spot

**Sets (written as templates)**

- Examples to start with: Horns, Horns Iverson, 1-4 high, Floppy, Elevator, Spain pick-and-roll, Chicago action, Zipper, UCLA, Stack, Box, Hammer, 5-out motion, Flex
- Each template records: starting spots, roles (ball-handler, screener, cutter, shooter, big), the ordered actions, timing windows, and the usual counters
- Templates are mirror-aware: the same set run to the right or left side is one set

**How a possession is matched**

1. Convert tracked movement into role trajectories on the court model, mirrored to one side.
2. Score how closely the trajectories follow each template's steps in order (sequence alignment that tolerates speed differences).
3. Output: set name, confidence, and where the live play broke from the template (counter, switch, broken play).
4. Possessions that match nothing are clustered as possible new sets for you to name.
5. Once enough sets are labeled, a learned classifier (an end-to-end deep sequence model, DeepHoops-style) works alongside the templates.
6. Each team builds a playbook library over time: MSU's sets and every opponent's.

**Your configuration hypotheses become countable**

- "Handoff goes right, with Carson Cooper on the left block and Jaxon Kohler on the right block" is a configuration the system can count, then value against the same handoff with a different alignment
- Same for "right-wing pick-and-roll with a shooter in the corner"

**Template sources**

- Your own coaching knowledge, published coaching clinics and playbooks, MSU film once available, opponent scouting

**Worked example**

&#91;embedded content: set recognition · Horns Iverson worked example\]

The first three steps follow the template; at step 4 the screener slips to the rim instead of setting the screen, so the possession is labeled Horns Iverson with a slip counter, and the counter itself becomes data.

**Set instances on a timeline (your 0–2 s, 2–7 s idea)**

- Every set instance records: start time t0, the time each phase begins, end time, all to 0.1 s on the game clock and the shot clock
- Example record: Horns Iverson from 0.2 s to 7.0 s of the chance; alignment 0.2–2.0 s, Iverson cut 2.0–4.1 s, wing entry 4.1–4.8 s, ball screen 4.8–7.0 s
- Execution speed per phase: cutter speed (m/s), time from screen arrival to cut (s), time from catch to next action (s)
- Defensive response per phase: reaction delay after each pass (ms), defender displacement (m), coverage chosen
- Spacing per phase: mean attacker spacing (m) and hull area (m²)
- Value per phase: possession value at each phase boundary, so a phase that adds or loses value is visible
- Tempo questions the data answers: did this set score more when run faster or slower than its own average? Where does the defense break?
- Counters and broken plays recorded as their own phases, never forced into the template

**Set taxonomy by playbook style**

Offense is organized in eight families; each named set carries its start alignment, ordered actions, counters and the geometric signature to look for in tracking.

| Family | What it covers | Examples |
| --- | --- | --- |
| Transition | Primary break, lanes, rim runs | Izzo's push off makes and misses |
| Early offense | Secondary actions before the half-court set | Drag, double drag, pistol |
| Half-court alignments (motion starts) | How a set begins, about 25 alignments | Horns, 1-4 high, Box, Stack, 4-high, Chest |
| Continuity systems | Repeating patterns | 5-out, 4-out 1-in, read and react, flex, shuffle, swing, blocker-mover, Princeton, triangle, spread |
| Ball-screen offense | Every ball-screen type and its reads | High, side, empty-side, step-up, Spain, double (Detroit) |
| Post offense | Entries and post actions | High-low, duck-in, post split, post iso |
| Off-ball screens and cuts | Screen and cut vocabulary | Down, flare, back, stagger, hammer, Iverson, UCLA, zipper, chin, rip |
| Special situations | Non-standard possessions | After timeout, BLOB, SLOB, end of clock or game, zone offense, press break |

**Full taxonomies (17 Oct)**

- Offense: 18 families, 55 sub-families, 419 named items, about 96 new sources. Ball screens are split into five independent parts (handler location, screen angle, screener's arrival, screener's action after, handler's read), so pieces are labelled on their own and named sets are combinations of them. Nine more MSU sets found (2015–2024). File: `docs/taxonomy/offense_full.md` in the repo.
- Defense: 18 families, 63 sub-families, about 210 named schemes and coverages, about 100 sources, with a per-second label schema. File: `docs/taxonomy/defense_full.md`.
- Every detection threshold in both files is a proposal, to be calibrated on hand-labelled MSU possessions.
- Key detection rules: man vs zone from whether a defender travels with a cutter through the lane (≥ 6 m cut, ≥ 70% of the path); scheme changes allowed only within ±1 s of a trigger (high-post catch, post catch, 2nd perimeter pass, ball screen, handoff, shot clock at 10 s); ball-screen coverage from the screener's defender's depth 0.3 s after contact; pack line when ≥ 3 off-ball defenders are within 5.1816 m (16 ft) of the rim, with the 16-17 ft band (named-spot decision 5, 23 Oct).
- Not found in any source: MSU's 2025-26 ball-screen coverage, MSU's press and press break, and a named D1 team that switches zone to man on a ball screen. Film decides these.

* European terms are kept as secondary labels in the vocabulary map; Synergy play types are a separate outcome label
* Defense taxonomy: man principles (pack line, gap, deny/top-lock, no-middle), 13 ball-screen coverages, off-ball screen coverages, post defense, zones including match-up, presses, junk defenses, and mid-possession scheme changes

**MSU's documented system**

- Identity: rebounding (the "War" drill, "hit-find-fetch"), pushing the ball after makes and misses, man-to-man about 90% of the time with a 2-3 zone as a change-up
- Ball-screen defense: historically flat or hard hedge; 2024-25 aggressive hedge-and-recover with some blitzing; 2025-26 coverage not publicly described, so film will decide
- About 20 MSU sets found with full sequences, including Chest, Chest Down, 14-Circle, Detroit (double ball screen), Hawk Double Cross, Rip to Mid Screen Iso, Over-Under, DHO Horns Chin, 4-High Iverson Curl, Down Screen DHO Veer ATO, DHO Clear Lob, MSU Zipper ATO, Special (vs 2-3), Screen the Inbounder (BLOB) and Line-1 (SLOB)
- Most public diagrams date from 2015 to 2023, so each template is confirmed against current film before it is trusted
- 2026-27: Kohler and Cooper leave, so templates must not overfit two-big lineups

**Template sources, ranked**

1. [FastModel PlayBank](https://playbank.fastmodelsports.com): frame-by-frame diagrams of many MSU sets, the closest thing to a template format
2. [FIBA Europe, Basketball Terminology (2024)](https://assets.fiba.basketball/image/upload/documents-corporate-regional-offices-europe-programs-fiba-europe-coaching-certificate-fiba-europe-basketball-terminology.pdf): a free, authoritative glossary for actions, coverages, zones and presses
3. Coach's Clipboard "Michigan State Sets" and the Tom Izzo Open Practice Series

Plan: hand-label 30–50 MSU possessions per set family from the free games to confirm which templates are still in use. Full taxonomy with about 115 sources: `research/set_taxonomy.md` in the project.

**Requirements (testable): movement grammar, actions, sets**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-ST-01 | Shall | Movement primitives per player from the XY path (stand, jog, sprint, the cut types, set screen, use screen, seal, relocate, lift, drift, rim run, corner sprint, closeout), each with start and end descriptors, path shape, speed, duration | label; m; m/s; s | Imputed stretches produce no primitives | F1 ≥ 0.85 on 500 labelled primitives (proposal) | CG-05, DT-08 → ST-02 |
| R-ST-02 | Shall | Actions built from primitives in relation; on-ball screens use the strict and loose rules of R-ST-17 (one definition, not a third). (rev. 18 Oct) | label; s; m | None | Screens (strict rule): precision >= 90%, recall >= 85% on gold (proposal). | ST-01 → DF coverages, VL |
| R-ST-03 | Shall | Configuration snapshot at every action start: all 10 positions, spots and roles | m; labels | None | Present for 100% of actions | CG-05 → H1, H2, configuration value |
| R-ST-04 | Shall | Set templates: family and sub-family ID from the full taxonomy, start spots, roles, ordered actions, timing windows, counters, mirror-aware | template file | None | Every template has every field and Aldemir's review mark | Taxonomy, PlayBank, film → ST-05 |
| R-ST-05 | Shall | Set match per chance outputs the coaching name (namespaced per R-ST-22) and its broadcast phrase (R-MD-31), with calibrated confidence. (rev. 18 Oct) | label; 0–1 | Below threshold: compositional name (ST-06) | Top-1 family agreement with coach labels ≥ 80% and top-3 ≥ 95% on 125 MSU chances first, read with the lower bound at 0.70 (proposal); confidence ECE ≤ 0.05. | ST-02, ST-04 → VL, H6 |
| R-ST-06 | Shall | Compositional name and full action sequence for every chance, matched or not | text; ordered IDs | None | 100% of chances carry both | ST-02 → ST-09 |
| R-ST-07 | Shall | Set instance timeline: t0, each phase start, end, on the game and shot clocks | s (0.1 s) | None | Phase boundaries within ±0.5 s of gold in ≥ 90% (proposal) | ST-05 → ST-08, H6 |
| R-ST-08 | Shall | Per phase: execution speed (cutter speed m/s, screen-to-cut delay s, catch-to-action time s), spacing (m), hull area (m²), defensive reaction delay (s) and value at the boundary, the last taken only from a validated value layer (R-VL-01); null, not a placeholder, until it passes. (rev. 18 Oct) | m/s; s; m; m²; ms; points | None | Recomputation from tracks equals stored values; screen-to-cut delay and catch-to-action time within +/- 80 ms of hand timing on >= 80% of 100 phases (share initial value, to calibrate); value column null until the R-VL-01 layer gate passes. | ST-07 → H6, VL |
| R-ST-09 | Shall | Unmatched chances clustered as candidate new sets and queued for naming | cluster ID | None | Every cluster of ≥ 5 chances reaches HR | ST-06 → HR, ST-04 |
| R-ST-10 | Shall | Labelled set sample: per family, a family is scored on its own from 125 instances from ≥ 5 different games; below that it is reported with its interval and rare families are pooled into the groups the label set names, split by game (no game in both train and test). (rev. 18 Oct) | count | Rare families: all instances found | split file lists game IDs. | Aldemir, HR → gold sets |
| R-ST-11 | Shall | Template status: documented, confirmed on current film, or retired, with the date | label | None | No template used in value or prediction unless confirmed | Film → ST-05 |
| R-ST-12 | Shall | Templates are defined by role (handler, screener, roller or popper, spacer, cutter, post), never by player name or ID, so any season's roster matches. (rev. 18 Oct) | template | None | On the first 2026-27 footage the template match rate is within 10 points of the 2025-26 rate (proposal); 0 templates reference a player ID. | ST-04 → ST-05 |
| R-ST-13 | Should | Learned sequence classifier alongside templates | label; 0–1 | Not before 300 labelled chances | Kept only if it beats templates by ≥ 3 points on held-out games (reported; 300 labelled chances can show 5.6 points at best) | Labels → ST-05 |
| R-ST-14 | Should | Playbook library per team: set frequency per game and per season | count | None | Library updates after each processed game | ST-05 → OS |
| R-ST-15 | Should | European and NBA terms as secondary labels through the vocabulary map | label | College terms stay primary | Every secondary label resolves to a college entry | MD-10 → reading sources |
| R-ST-27 | Should | Store continuous lane time per offensive player (s) and the longest stay per chance, as a measure of post pressure and of 3-second risk. (added 18 Oct; was N-ST-01) |  |  | Lane time recomputes from player positions (lane = \|x\| <= 1.83 m, y <= 5.79 m from the end line) within 0.1 s; every PBP 3-second violation shows a stay >= 3.0 s. | Lands in: New column chances.max\_lane\_stay\_s and per-player aggregate in profile\_snapshots. |
| R-ST-28 | Shall | The movement-primitive cut vocabulary covers every OFF.F8.2 path cut (UCLA, Iverson, zipper, flash, V, L, shuffle, flex, I, banana, pop-out, thru, 45, weak-side baseline, dive) with one geometric signature each; sequence labels (give-and-go, blind pig, delayed, stampede) are tags on top of primitives. (added 18 Oct; was N-ST-02) |  |  | Every OFF.F8.2 cut has a code and a signature with numbers; F1 >= 0.80 per cut on >= 50 labelled instances (proposal). | Lands in: see docs/data/gap\_closures\_round2.md |
| R-ST-29 | Shall | Every ball screen stores the screener's arrival code (OFF.F5.3) and arrival speed (m/s, mean over the last 1.0 s). (added 18 Oct; was N-ST-03) |  |  | Code present on 100% of ball screens; >= 80% correct on 200 labelled screens (proposal). | Lands in: screens.screener\_arrival\_code; screens.screener\_arrival\_speed\_mps |
| R-ST-30 | Should | Each ball screen stores the OFF.F5.6 spacing tags of the off-ball attackers at the screen moment. (added 18 Oct; was N-ST-04) |  |  | Tags recompute from the snapshot; >= 80% agreement with labels on 200 screens (proposal). | Lands in: screens.spacing\_tags |
| R-ST-31 | Should | Each chance stores paint touches (catch or dribble inside \|x\| <= 1.83 m, y <= 4.19 m) and the time to the first one. (added 18 Oct; was N-ST-05) |  |  | Recomputes from touches/dribbles; first paint touch within +/- 0.20 s of gold (proposal). | Lands in: chances.paint\_touches; chances.first\_paint\_touch\_s |
| R-ST-32 | Should | Each chance stores passes, ball reversals (sign change of x with \|x\| >= 3.0 m both sides) and time from the first frontcourt catch to the shot. (added 18 Oct; was N-ST-06) |  |  | Counts recompute; reversal count agrees with labels on >= 90% of 200 chances (proposal). | Lands in: chances.n\_passes; chances.n\_reversals; chances.frontcourt\_to\_shot\_s |
| R-ST-33 | Shall | Mismatch hunting: Per ball screen and isolation, whether the offense targeted a specific defender (screener's defender chosen by the offense, re-screen until the switch, clear-out after a switch); per defender per game, the share of the opponent's ball screens he defended and the PPP allowed. (added 18 Oct; was N-ST-07) |  |  | Hunted flag agrees with coach labels on ≥ 80% of 200 actions (proposal); shares recompute from tracks. | Lands in: ball\_screens.hunted\_defender\_id, defender\_game.hunted\_share |
| R-ST-34 | Shall | Zone recognition lag: After a defensive scheme change to zone (R-DF-05), the possessions and seconds until the offense runs a zone alignment or zone set (R-ST-24), and the PPP before and after recognition. (added 18 Oct; was N-ST-08) |  |  | Recomputes from scheme\_changes and set\_instances; reported per change with n. | Lands in: scheme\_changes.offense\_recognition\_poss, .offense\_recognition\_s |
| R-ST-35 | Shall | End-of-clock possessions: Possessions whose first shot or turnover comes with shot clock ≤ 7 s, and end-of-period possessions (start ≤ 35 s left), store: the action used (bailout ball screen, isolation, set), the shooter, shot quality (R-VL-04), result. (added 18 Oct; was N-ST-09) |  |  | 100% of qualifying possessions recorded; counts per team per game; descriptive when n is below R-VA-05. | Lands in: possessions.late\_clock\_flag, late\_clock\_action |
| R-ST-36 | Shall | Movement primitives include forward run, defensive slide, crossover run and backpedal, classified from heading minus torso facing (45/135-degree edges) with ankle-crossing for crossover runs, each with mean and peak speed (m/s) and duration (s). (added 18 Oct; was N-ST-10) |  |  | F1 >= 0.80 per class on >= 50 labelled segments each (proposal); torso-facing error <= 20 degrees median (R-DT-10); segments shorter than 0.40 s never stored. | Lands in: movement\_primitives.dir\_rel\_torso\_deg |
| R-ST-37 | Should | Continuity and rule-based system chances store the system code and completed cycles, and team-games report system share of half-court chances. (added 18 Oct; was N-ST-11) |  |  | System label agrees with Aldemir's labels on >= 80% of 100 chances (proposal); cycles recompute from the action sequence. | Lands in: set\_instances.system\_code; set\_instances.cycles\_completed |
| R-ST-38 | Should | Unsupervised action dictionary (possession sketches, \[L13\]) learned from our tracks beside the role templates, used to find recurring structures the templates miss and to audit template matches. (added 18 Oct; was N-ST-12) |  |  | Dictionary versioned; share of chances whose sketch cluster disagrees with the template match reported per game. | Lands in: movement\_primitives, set\_instances |
| R-ST-39 | Shall | Every screen is one atomic tag (on-ball, hand-off or off-ball); combinations (Ram, Spain, screen-the-screener before or after) are derived from the tag sequence, never tagged directly; team play names are optional labels and every set is describable in atomic terms (Aldemir 24 Oct). | label | None | 0 combinations stored as primary tags; every combination resolves to its atomic sequence. | Screens → ST-05, ST-06 |
| R-ST-40 | Shall | Post-ups are recorded Synergy-style, with post touch and seal as separate labels (Aldemir 23 Oct). | label | None | Post touches and seals agree with hand labels on >= 80% of 100 post possessions (proposal). | Bigs → DF-07b, VL |

**Taxonomy additions of 18 Oct (inbox 002)**

Research added 482 items: 258 offense items (MSU sets 2024-26, other Big Ten teams, ball screens, handoffs, off-ball screens and cuts, special situations, zone and press offense), 65 defense items plus 13 detection primitives, and 159 motion starts. No opened source gives any set timing in seconds, so every timing window is a proposal to fit on film. Files: `docs/taxonomy/offense_full.md`, `docs/taxonomy/defense_full.md`, `docs/taxonomy/motion_starts.md`; detection signatures for each item are listed in `coord/requirements_inbox/002-taxonomy-additions.md` §2.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-ST-16 | Shall | Every taxonomy item carries a detection signature in metres, degrees, seconds and m/s, tagged sourced or proposal | signature | Items no source defines ("Wheel", "inverted stagger", "catch" coverage) stay human-only labels until defined from film | Each item has a signature or the human-only tag | Taxonomy files → ST-04 |
| R-ST-17 | Shall | Both screen rules stored for every screen: strict (screener ≤ 0.3 m/s for ≥ 0.5 s within 1.2 m of the user's path) and loose (< 0.6 m/s for ≥ 0.3 s), with which one fired; reports use strict, loose is the sensitivity view | flag | None | Both flags present on every screen | ST-02 → DF coverages |
| R-ST-18 | Shall | Shared offense primitives: pop to mid-range and to the arc, short roll, ghost, handoff (strict and standard), fake handoff, dribble-at, elevator, stagger, double, weave, double-high (trade, sink), "77" (drag, stagger, wall), roll-and-replace, slip-to-arc, empty-side tag, dunker-spot big | label; s; m | None | F1 ≥ 0.80 per primitive on ≥ 50 labelled instances (proposal) | ST-01 → ST-05 |
| R-ST-19 | Shall | Alignment snapshot when the handler first slows below 2 m/s with the ball inside y = 9 m (or at the first pass after crossing half-court), matched to all alignment families (including 3-out 2-in, two-guard front, triangle, 2-1-2 and 1-3-1, post-entry, wing dribble entry, elbow entry, 4-out 1-in, 1-4 low); a possession can be "start matched, continuation unknown" (rev. 18 Oct) | label; m | None | Accepted matches agree with gold alignment labels in >= 85% of possessions (initial value, to calibrate); acceptance rule mean error < 1.8 m and margin > 0.4 m (proposal). | CG-05 → ST-05 |
| R-ST-20 | Shall | One screen moment for offense and defense labels: the time of minimum screener-to-on-ball-defender distance | s | None | All screen-linked labels reference it | ST-02 → DF-06 |
| R-ST-21 | Shall | One canonical template per item: `motion_starts.md` holds start and signature, `offense_full.md` holds the MSU evidence for the 13 shared sets | rule | None | No item has two canonical templates | Taxonomy → ST-04 |
| R-ST-22 | Shall | Names that collide are namespaced (`MSU.`, `zone.`, `blob.`, `press.`, `def.`), e.g. "Chicago" the action vs the zone set | label | None | 0 duplicate names in the template library | MD-10 → ST-04 |
| R-ST-23 | Shall | Special-situation rules layer: ball at the inbounder's disposal, first legal touch, burned inbound, clock audit in the last 60 s, end-of-game inbound bucket by time left (rev. 18 Oct) | s; label | Inbounder out of frame: from PBP and whistle, flagged | Each special-situation event within ±0.2 s of gold in >= 90% (share initial value, to calibrate). | DT-14, SY-01 → ST-05 |
| R-ST-24 | Shall | Zone and press offense events: zone screen, gap drive with kick-out, saddle dribble, trap-breaker timing (pass after the second defender arrives), press-break spacing and reversals | label; s; m | None | Agrees with gold ≥ 80% (proposal) | DF-04, ST-02 → VL |
| R-ST-25 | Shall | Team style measures: share of possessions matching any template, ball-screen concentration, time to first shot | %; s | None | Reported per team per season | ST-05 → OS |
| R-ST-26 | Should | Lob detection from ball height (apex ≥ 3.5 m) once 3D ball works; until then a catch at r < 1.5 m by a receiver moving to the rim at ≥ 3 m/s | label | None | ≥ 80% on 100 labelled lobs (proposal) | BL, CG-11 → ST |

## Defensive structure

Every second, the system knows who is guarding whom, who is helping, and how the defense answered the last action.

- Matchup inference: each defender's assignment, every second (hidden-Markov approach from the review)
- Help position: distance from the ball, from his own man, in the gap or not
- Rim protector: who is under the rim (your "player C") and how far he is from the play
- Coverage per action: switch, drop, hedge or show, blitz or trap, ice, go under, go over, top-lock, deny
- Zone or man, and which zone (2-3, 3-2, 1-3-1, match-up); full-court or half-court press
- Rotations: help-and-recover timing, reaction delay after each pass, closeout distance and speed
- Shell shape: spacing between defenders, team centroid, area covered
- Switch outcomes: mismatches created (size, speed) and how long they last
- Rebounding: box-outs, how many crash the glass, who leaks out
- Transition defense: how many get back, cross-matches, who stops the ball
- Fouls: who fouls whom, where, foul trouble and its effect on aggressiveness

**Live scheme state, every second**

- A scheme label every second on both ends: man (pack line, pressure, deny), switch-everything, 2-3, 3-2, 1-3-1, match-up zone, box-and-1, triangle-and-2, full-court press (1-2-1-1, 2-2-1), half-court trap, junk
- Changes are detected as they happen: a 2-3 that turns to man after a ball screen is two states with a timestamp between them, not one label
- Signals used: whether defenders follow a man or guard an area (correlation of each defender's movement with an attacker vs with the ball), how defenders exchange attackers when they cross zones, starting shape after a made basket
- Smoothing so one odd second does not flip the label, plus a confidence score; low confidence goes to review
- Per chance: the sequence of scheme states, the attack that triggered each change, points scored in each state
- Ball-screen coverage per screen, off-ball screen coverage per screen, post defense (front, three-quarter, behind) per post touch
- MSU's own defense gets the same treatment

**Requirements (testable): defense**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DF-01 | Shall | Matchup per defender per second as a posterior probability over the five attackers, from a model in which a defender's expected position is a weighted mix of his attacker, the ball and the rim \[L2\]; stored as top-1 and probability. (rev. 18 Oct) | roster ID; 0–1 | Zone seconds: assignment = area, not man | top-1 agrees with hand labels on ≥ 85% of 300 defender-seconds sampled across ≥ 5 games; probabilities calibrated (ECE ≤ 0.05). | DT, ID → player vs player, VL |
| R-DF-02 | Shall | Help position per defender per second: distance to ball, to own man, in the gap or not | m; flag | None | Recomputes from tracks; flag agrees with gold ≥ 90% (proposal) | CG-07 → DF-08, VL |
| R-DF-03 | Shall | Rim protector per second (the "player C" under the rim) and his distance to the ball (rev. 18 Oct) | ID; m | No defender within 3 m of the rim: "none" | Recomputes from tracks; rim protector ID agrees with gold in >= 90% of seconds (initial value, to calibrate). | CG-05 → shot quality, matchup layer |
| R-DF-04 | Shall | Scheme state per second where ≥ 8 players are mapped; otherwise per possession phase (transition, half-court) with the scheme carried and flagged carried. (rev. 18 Oct) | label; 0–1 | Dead ball: last state held, marked "dead" | share of seconds with observed vs carried scheme reported per game. | DT, DF-01 → DF-05, VL, H7 |
| R-DF-05 | Shall | Scheme change event: time, from state, to state, triggering action | s; labels | Changes during cuts or replays: time interval, not a point | ≥ 85% of changes found within ±2 s; ≤ 1 false change per game (proposal) | DF-04, ST-02 → H7 |
| R-DF-06 | Shall | Merged into R-DF-16: Ball-screen coverage per screen in the R-DF-16 two-level form: coarse class (contain/drop, show/hedge, two-on-ball, switch) always; fine coverage (13 taxonomy F3 classes) stored when the fine classifier has passed its validation gate (>= 75% on >= 300 labelled screens from >= 5 games), else fine = unknown; published outputs show the fine label only where its per-screen confidence >= 0.8. (rev. 18 Oct) | label | Screens not seen in full: "partial" | Coarse >= 85% agreement with coach labels on >= 200 screens from >= 5 games for first release (initial value; R-DF-16 target 90% by season end); fine >= 75% on the gate set; 0 published fine labels with confidence < 0.8. | ST-02, DT → VL, OS |
| R-DF-07 | Shall | R-DF-07a: Off-ball screen coverage per screen. (split 18 Oct) | label | None | >= 80% correct on gold (proposal). | ST-02 → VL |
| R-DF-07b | Shall | Post defense (front, three-quarter, behind) per post touch, plus double-teams: where the double comes from (top, baseline, strong-side wing, weak side), trigger (on catch, first dribble, turn), time from catch to double (s) and the rotation behind it; double = 2 defenders within 1.5 m of the holder for >= 0.5 s. (split 18 Oct) |  |  | post position >= 80% and double-team label >= 85% agreement on 100 post touches (proposal). |  |
| R-DF-08 | Shall | Rotation measures: reaction delay after each pass, closeout distance and speed (rev. 18 Oct) | ms; m; m/s | Passes under 0.3 s flight: delay not measured | Delay within ±0.10 s of hand-timed gold (K16) in >= 80% of 200 passes (share initial value, to calibrate); closeout distance within 0.3 m and speed within 0.3 m/s (initial values, to calibrate). | BL-04, DT-08 → CO, VL |
| R-DF-09 | Shall | Switch mismatch: height difference, speed difference, duration | cm; m/s; s | None | Present for every detected switch | DF-06, FD-04 → VL, matchups |
| R-DF-10 | Shall | Merged into R-DF-20 (18 Oct): Transition defense: defenders back by second, who stops the ball, cross-matches | count; ID | Off-screen defenders via DT-07 | Agrees with gold ≥ 90% (proposal) | TR, DT-07 → TR-03, VL |
| R-DF-11 | Shall | Shell shape per second: centroid, spread, covered area | m; m² | None | Recomputes from tracks | CG → DF-04 features |
| R-DF-12 | Shall | Press detection for NCAA rules: full-court or half-court, named press; presses are found after a throw-in (after a make or a dead ball) and also after a live-ball change (defensive rebound, steal, block), and a trap in a frontcourt zone (wing or arc) counts as a press trap, not only a trap in the backcourt (owner decision OD-TRN-1, 23 Oct 2026; the NBA narrowing, throw-in only and backcourt only, stays a named variant; the live-ball hold time 2.0 s and the zone-trap distance 6.75 m from the rim are placeholders until checked on MSU video and college play-by-play) | label | None | Press seconds found ≥ 95%; name correct ≥ 80% (proposal) | DT → DF-04 |
| R-DF-13 | Shall | MSU's own defense measured with every DF row | same | None | Same tests on MSU defensive possessions | DF rows → MSU scouting |
| R-DF-14 | Should | Scheme policy by context: after make vs miss, score, period, opponent | % by context | n < 30 per cell: descriptive only | Table per opponent per season | DF-04 → OS, PR |
| R-DF-22 | Should | Per defender-second, store a denial flag (man one pass away, within 1.50 m, inside the lane at 55-95% of the ball->man segment, offset <= 0.60 m, hand in lane when visible) with the lane offset (m). (added 18 Oct; was N-DF-01) |  |  | Agrees with labels on >= 80% of 300 labelled defender-seconds (proposal). | Lands in: defensive\_matchups.deny\_posture; defensive\_matchups.deny\_lane\_offset\_m; defensive\_matchups.deny\_hand\_in\_lane |
| R-DF-23 | Shall | Each possession stores the defensive pick-up point: time, the handler's distance from the attacked rim (m), class from config/named\_spots.yaml pickup\_\* (by y: 21.2598 / 12.700 / 7.75 m, M-DEF-080; none; frontcourt start), with the distance classes 18.71 / 14.00 / 9.50 m kept as a named alternative and the picking-up defender, using the 1.83 m for >= 1.0 s rule. (added 18 Oct; was N-DF-02) |  |  | Recomputes from tracks; class agrees with labels on >= 85% of 200 possessions (proposal); pickup\_y within 1.0 m of a hand-marked point on 50 possessions. | Lands in: possessions.pickup\_ts\_ms; possessions.pickup\_y\_m; possessions.pickup\_class; possessions.pickup\_defender\_id; possessions.pickup\_handler\_speed\_mps |
| R-DF-24 | Should | Per player-season, report the in-foul-trouble minus normal difference in on-ball distance (m), contest rate, contest distance (m), help share and fouls per 100 possessions, matched on half and margin band, with 95% intervals. (added 18 Oct; was N-DF-03) |  |  | Interval reported for players with >= 30 defensive possessions in each state; descriptive only below that. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-DF-25 | Shall | Hot-shooter response: When an opponent shooter makes ≥ 2 straight field goals or ≥ 3 threes in a half (config, proposal), measure the defense on his next 5 catches: distance at catch (m), denial or top-lock rate, defender change, help kept off him; and the possessions until the change. (added 18 Oct; was N-DF-04) |  |  | Recomputes from tracks; reported per trigger with n; triggers listed per game. | Lands in: hot\_shooter\_responses |
| R-DF-26 | Shall | Get-back onset per defender: After each change of possession, each defender's onset time (s): first moment his velocity toward his own rim exceeds 2.0 m/s; plus a "late get-back" flag when onset > 1.5 s while the ball is advanced (proposal thresholds). (added 18 Oct; was N-DF-05) |  |  | Onset recomputes from tracks; flag agrees with coach labels on ≥ 80% of 100 cases; off-screen defenders marked estimated (R-DT-07). | Lands in: transition\_defense.onset\_s, .late\_flag, .estimated |
| R-DF-27 | Shall | Ball-screen coverage outcome table: per screen, coarse and fine coverage, handler action (pull-up, drive, pass to roller, pass to perimeter, reject, reset), chance result and points; coverage effect estimated with adjustment for handler, screener, location (r, θ) and shot clock. (added 18 Oct; was N-DF-06) |  |  | Table complete for 100% of detected screens; effect estimates with game-clustered 95% intervals. | Lands in: screens (outcome columns) |
| R-DF-28 | Should | For every jump shot, store the shooter's landing point, drift (m), the nearest defender's foot distance to the landing point at landing (m) and an encroachment flag; the flag never creates a foul. (added 18 Oct; was N-DF-07) |  |  | Landing point within 0.30 m of gold on 100 labelled jump shots (proposal); encroachment flag agrees with labels >= 85%; 0 fouls created from it. | Lands in: shots.landing\_x\_m; shots.landing\_y\_m; shots.landing\_drift\_m; shots.landing\_def\_dist\_m; shots.landing\_space\_encroached |
| R-DF-29 | Should | When a post is fronted, store whether weak-side lob help is present (within 2.0 m of the rim->post line or 2.5 m of the rim), the helper, and every lob over the front (apex >= 3.35 m, receiver r <= 2.0 m) with its result. (added 18 Oct; was N-DF-08) |  |  | Fronted flag agrees with labels >= 85% on 100 post possessions; lob outcomes equal shot/turnover records on 100% (proposal). | Lands in: passes.apex\_height\_m; passes.is\_lob\_over\_front; post\_touches.fronted; post\_touches.lob\_help\_present; post\_touches.lob\_help\_defender\_id |
| R-DF-30 | Should | Pressure before and after the bonus: Within a half, compare on-ball distance (m), contest distance (m), reach-in and steal attempts per possession before and after the defending team's 7th and 10th team fouls. (added 18 Oct; was N-DF-09) |  |  | Estimates with n and 95% interval per team per game; pooled per season. | Lands in: team\_half\_pressure |
| R-DF-31 | Should | Ghost defence: a model of where an average defender would stand given the 5 attackers and the ball, trained on population tracks we hold; per defender-second, deviation from the ghost (m) and the value change associated \[L12\]\[L2\]. (added 18 Oct; was N-DF-10) |  |  | Ghost model out-of-sample position error reported; deviations only where σ ≤ 0.5 m. | Lands in: defensive\_matchups.ghost\_dev\_m |
| R-DF-32 | Shall | At the noisiest tracking tier, post, face-guard, lob and stunt labels abstain and report the abstention with its reason (Aldemir 23 Oct). | label | None | Abstention share per label and tier reported per game; 0 such labels emitted at the noisiest tier. | Defense → DF rows |

**Requirements (testable): defense, added 18 Oct (inbox 002)**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-DF-15 | Shall | Defense primitives: shape match (mean defender-to-attacker distance after optimal pairing), one on the ball, chaser, distance to each zone template, fake trap, recover, step-and-release (Izzo one-step help), jailbreak, split | label; m; s | None | F1 ≥ 0.80 per primitive on ≥ 50 labelled instances (proposal) | DT, CG → DF-04, DF-06 |
| R-DF-16 | Shall | Two-level ball-screen coverage: 4 coarse classes (contain/drop, show/hedge, two-on-ball, switch) always, then the fine coverage when the K04 gate passes; drop depth in sourced bands (high 0.6-1.83 m, standard 1.83-3.05 m, deep > 3.05 m) measured 0.3 s after the screen moment; these bands are event classes, separate from the per-frame pnr\_big\_\* labels of config/named\_spots.yaml. Stored per screen: coarse class always; fine coverage (13 taxonomy F3 classes) only after the fine classifier passes its gate (>= 75% on >= 300 labelled screens from >= 5 games), else fine = unknown; screens not seen in full are "partial"; published outputs show a fine label only at per-screen confidence >= 0.8 (from R-DF-06). (rev. 18 Oct) | label; m | None | Coarse >= 85% (first release) rising to >= 90% by season end, fine >= 75% on the gate set (>= 300 screens, >= 5 games); depth within 0.5 m of gold on 100 screens (initial value, to calibrate). | ST-20 → DF-06 |
| R-DF-17 | Shall | Zone discriminators: 3-2 vs 1-2-2 by the top defender's height above the wings, 2-1-2, point zone, 2-3 and 1-3-1 match-ups, amoeba high-post triple; borderline cases report both probabilities | label; m | None | Named zone ≥ 85% of seconds (proposal) | DF-15 → DF-04 |
| R-DF-18 | Shall | Press templates and policies: full-court shapes, press set-up time vs the opponent's inbound lag (press beaten early), press after makes vs after rebounds, contain vs trap, zone-press fall-back | label; s | None | Press label ≥ 80% (proposal) | DT, MD-02 → DF-12 |
| R-DF-19 | Shall | Scheme-change triggers stored with each change as features: timeout after a run, "not working" (opponent PPP over the first 10 half-court possessions, stored with n and interval), inbound-only scheme, score and clock state, rim-protector foul trouble, opponent hot shooter (R-DF-25), opponent lineup change, after a timeout; each change stores possessions elapsed since its trigger; no report states that a trigger caused a change without the registered identification design of R-HY-08. (rev. 18 Oct) | label | None | Every scheme\_changes row has a trigger code or "none found"; lag in possessions recomputes (0 differences); 0 causal claims without a design field. | DF-05, EV-15 → H7 |
| R-DF-20 | Shall | Get-back clocks kept as separate fields: first defender at r ≤ 1.5 m of his rim, at r ≤ 2.5 m, and first defender back past r 6.75 m or half-court; plus ball stopped, defenders back at 2, 3 and 4 s, transition wall, swap of a mismatched defender (rev. 18 Oct) | s; count | None | Each field present per possession; get-back times within ±0.5 s of gold in >= 90% (initial value, to calibrate). | DT, TR → TR-12, H11 |
| R-DF-21 | Shall | MSU-specific checks from documented principles: high-post flash denial, jump to the ball, 3v2 stack rule, transition-defense flag | label | Principles unconfirmed for 2025-27 stay flagged until film confirms them | Agreement with Aldemir's labels ≥ 85% (proposal) | DF-15 → MSU scouting |

## Value and scoring

The scoring engine is possession value centered on the ball-handler: it is recalculated on every pass, and every action is credited with the change it caused.

**Possession value**

- Expected points at every moment, from the full 10-player state, the shot clock and the ball-handler frame
- Change in value per action (screen, pass, cut, drive), credited to the players involved
- Separate pieces for pass, shot and turnover chances, so a wrong decision shows separately from a bad shot

**Configuration value**

- Value of a set or alignment against the same action with a different alignment (your corner-shooter and two-bigs examples)
- Every configuration stat reported with its count and an uncertainty range

**Players**

- Shot quality: expected points per shot from location, contest, type and shooter
- Decision quality: value of the option taken against the best option open at that moment
- Off-ball value: how many defenders a player pulls (gravity), spacing he creates, screens that free a teammate
- Player vs player: points created and allowed in direct matchups, with the help defender's effect counted
- Within-game fatigue: continuous minutes, speed decline, effect on value

**Chemistry**

- Pair and lineup interaction terms: does A plus B beat what A and B do separately
- Passing networks: who passes to whom, more or less than expected
- Movement coordination: how in sync two players move (relative phase, timing of cut after screen)
- Screener and ball-handler timing on pick-and-rolls and handoffs
- Defensive cohesion: clean switches, rotation timing as a unit

**Coaches**

- Sets called after timeouts and their value
- Substitution patterns and rotation minutes
- Halftime adjustments: what changes in the second half
- Timeout timing against opponent runs
- Same for the opposing coach, and head-to-head history

**Game flow**

- Runs and momentum: whether value really changes after a run, or only feels like it

**Event-chain value**

- Value credited along the whole pass chain: scorer, assister, the pass before the assist, the screener, the player whose gravity opened the lane
- Value of a drawn foul: points from free throws plus the change in the next possessions (bonus, foul trouble on a key defender)
- Value of an offensive rebound by chance number
- Value lost per turnover type and per location

**Neural sequence model (the end-to-end layer)**

- Input: every frame's 10-player + ball state in metres, the global metadata, the event stream
- Output: probability of each possession outcome (score 2, score 3, foul drawn, turnover, miss) updated every 0.1 s
- Trained first on public full-court tracking, then fine-tuned on our MSU games
- Its predictions are checked against the simpler counted models; a gain must survive the held-out season

**Requirements (testable): value**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VL-01 | Shall | Possession value in three layers stored side by side with a coverage flag per possession-second: (1) PBP-state value every second for every D-I game (score, time, start type, shot clock, fouls); (2) location value when ball and shooter are mapped; (3) full-tracking value at 10 Hz only when >= 8 players and the ball are mapped, and only after gates G1-G4 pass on two games; a layer is used in reports only if it beats the layer below. (rev. 18 Oct) | expected points | Dead ball: value of the coming inbound or free throws | Each layer calibrated on held-out games (10-bin ECE <= 0.03 on the points-per-possession scale); each higher layer beats the one below on held-out log loss of the terminal outcome; gate record shows G1-G4 pass before the first 10 Hz row. | Tracks, events → every value row, PR |
| R-VL-02 | Shall | Value change per action credited by a written rule, and credits for each action sum to the value change within 1e-6. (rev. 18 Oct) | points | None | test on all rows of value\_credits. | VL-01, EV-12 → players, H5 |
| R-VL-03 | Shall | Separate pass, shot and turnover parts of value | probability; points | None | Each part calibrated as VL-01 | VL-01 → decision quality |
| R-VL-04 | Shall | Shot quality per shot in two stored versions: (i) shooter-agnostic xFG and xPts for a league-average D-I shooter from the R-EV-07 fields (location-only layer from D-I PBP shot locations; contest-aware layer from tracked shots), used for shot-making residuals; (ii) shooter-adjusted xPts adding the shooter prior, used for prediction. (rev. 18 Oct) | expected points | Shooters with < 50 attempts shrunk to their position group | Held-out games: contest-aware layer improves log loss over location-only by >= 1% with 10-bin ECE <= 0.02; contest coefficient has the expected sign with 95% interval excluding 0; mean predicted vs actual within 0.02 points per shot over >= 1,000 shots and within 0.05 per shot type with >= 200 shots. | EV-07 → VL-01, player cards |
| R-VL-05 | Shall | Decision quality = value of the option taken minus the expected value of the passing options at that moment (Cervone "shot satisfaction"), computed only when all passing options are mapped (>= 8 players); per player with n and 95% interval. (rev. 18 Oct) | points | Options defined by open passing lanes and shots (CG-07) | 100% of values carry an interval; values with n < 100 decisions are descriptive; on 100 decisions rated by Aldemir the sign agrees in >= 75% (initial value, to calibrate). | VL-03 → CO, players |
| R-VL-06 | Shall | Gravity = displacement of defenders from their expected (ghost) position given the offensive configuration (R-DF-31), not raw distance. (rev. 18 Oct) | m; points | None | ghost model passes its own validation first. | DT, ST → players, H5 |
| R-VL-07 | Shall | Matchup points created and allowed are shrunk toward position-group priors with possessions matched as weight; shown only above the R-VA-05 minimum count. (rev. 18 Oct) | points per 100 possessions | Matchups with < 30 possessions: descriptive only | values without a 95% interval: 0 | DF-01, VL-02 → matchup layer, props |
| R-VL-08 | Shall | Configuration value (set or alignment vs the same action in another alignment) with count and 95% interval | points per chance | Below the minimum count (R-VA rules): descriptive only | Every reported number carries n and interval | ST-03 → H1, H2 |
| R-VL-09 | Shall | Merged into R-VL-02 (18 Oct): Event-chain credit: scorer, assister, hockey-assist passer, screener, gravity player | points | None | Credits sum to the chance's value change | EV-03, VL-02 → H5 |
| R-VL-10 | Shall | Value of a drawn foul: free-throw points plus the change in the next possessions (bonus, foul trouble) (rev. 18 Oct) | points | None | Recomputes from events; mean drawn-foul value per type calibrated within ±0.05 points per decile as R-VL-01. | RF-03 → H4 |
| R-VL-11 | Shall | Value of an offensive rebound by chance number; turnover cost by type and location | points | None | Interval reported | SY-05, EV-10 → H3 |
| R-VL-12 | Shall | Every player-level estimate states its prior (population, position group), the effective sample size and the shrinkage factor. (rev. 18 Oct) | points | None | three fields present on every row of player-level outputs. | SY-06 → VL-04 to VL-07 |
| R-VL-13 | Should | The neural sequence model is optional (Should stays); it may be trained on our own tracks only; pre-training on research-only public tracking makes the model research-only (R-RG-04). (rev. 18 Oct) | probability | Pre-training data used only under its license (RG gate) | model card states training data licence. | Tracks, events → VL-01 |
| R-VL-14 | Shall | Each shot stores its shot-making residual (points minus shooter-agnostic expected points of R-VL-04) and, when the ball trajectory is available, a trajectory-based make probability (entry angle, depth, left-right) to reduce variance; shooter profiles report the shrunk residual per attempt with n and a 95% interval as of each date. (added 18 Oct; was N-VL-01) |  |  | Residual stored for 100% of shots with xPts; per-shooter estimate shrunk toward the position-group prior with n and interval; trajectory make probability calibrated (10-bin ECE <= 0.05) on held-out games before use. | Lands in: shots.shot\_making\_residual, shots.p\_make\_traj; profile\_snapshots |
| R-VL-15 | Should | Crash vs retreat decision per attacker at each missed-shot release: crashed (moved toward the rim ≥ 1.0 m in 1.0 s) or retreated, with the ORB probability gained and the transition-defence cost (opponent value after a DREB) \[L5\]. (added 18 Oct; was N-VL-02) |  |  | Decision label agrees with hand labels on ≥ 85% of 200 cases; value fields filled when ≥ 8 players are mapped. | Lands in: rebounds, transition\_phases |
| R-VL-16 | Shall | Defensive value credits go to on-ball and help defenders for contests, rotations, rim deterrence, closeouts, ball pressure, denial, box-outs and charges, each with its counterfactual basis, summed per 100 defensive possessions with an interval. (added 18 Oct; was N-VL-03) |  |  | Credits for every chance sum to its defensive value change within 0.01 xpts (bookkeeping test); interval on every player value; players ranked only with n >= 100 defensive possessions. | Lands in: shots.rim\_defender\_id; value\_credits.counterfactual\_basis |
| R-VL-17 | Should | Each shot stores its rim defender (within 1.52 m of the rim and of the shooter at release), and player profiles report rim field-goal percentage allowed and rim attempts deterred per 100 possessions. (added 18 Oct; was N-VL-04) |  |  | Rim defender agrees with labels on >= 90% of 100 rim attempts (proposal); rim\_dfg\_pct reported with n and 95% interval. | Lands in: shots.rim\_defender\_id; value\_credits.counterfactual\_basis |
| R-VL-18 | Shall | Rebound decomposition for every missed try: positioning (rebound probability per player from positions at rim contact), hustle (change from release to rim contact), conversion (secured given position) \[L4\]. (added 18 Oct; was N-VL-05) |  |  | Probabilities sum to 1 per miss within 1e-6; calibrated ECE ≤ 0.05 on held-out games. | Lands in: rebounds (new columns), value\_credits |

**Requirements (testable): chemistry and coaches**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CH-01 | Shall | Lineup and pair effects: ridge (RAPM) with informed priors from box and PBP data, penalty chosen by cross-validation over whole games, accuracy reported on held-out games against a prior-only baseline \[L10\]. (rev. 18 Oct) | points per 100 possessions | Lineups with < 50 possessions: descriptive only | held-out RMSE of stint margin per 100 possessions beats the prior-only model. | PBP, VL → PR matchup layer |
| R-CH-02 | Shall | Passing network per game and season: observed vs expected passes per pair | count; ratio | None | Expected counts sum to observed totals | EV-02 → chemistry, visuals |
| R-CH-03 | Shall | Movement coordination per pair: lag and relative phase of movements; cut timing after a screen (rev. 18 Oct) | s; degrees | Pairs with < 10 min together: descriptive only | Recomputes from tracks; cut timing after a screen within ±80 ms of hand timing on 100 cuts in >= 80% (initial value, to calibrate). | DT-08, ST → VL, H14 |
| R-CH-04 | Shall | Screener–handler timing on ball screens and handoffs (rev. 18 Oct) | ms | None | Within ±80 ms in >= 80% of 200 screens (share initial value, to calibrate). | ST-02 → H6, CH |
| R-CH-05 | Shall | Defensive cohesion: clean vs late switches, rotation timing as a unit | %; ms | None | Agrees with gold ≥ 85% (proposal) | DF-06, DF-08 → VL |
| R-CH-06 | Shall | Coach record: first set after each timeout and its value; substitution patterns; half-time adjustment = change from the last 600 s of the first half to the first 300 s of the second half in set mix, coverage mix, pace and PPP, with n possessions. Timeout timing vs runs moves to R-CC-02. (rev. 18 Oct) | labels; points; % | None | Computed for 100% of processed games; first ATO set label agrees with gold >= 85% (initial value, to calibrate); marked descriptive when n is below the R-VA-05 rule. | EV-11, ST, DF → PR, OS |
| R-CH-07 | Shall | Same coach record for each opposing coach, plus head-to-head history as defined in R-CC-05 | same | None | Present for every opponent | PBP, video → OS |
| R-CH-08 | Should | Runs and momentum use the R-MD-17 run definitions and are tested against the state model under a pre-registered hypothesis (beliefs register new-4, new-5, new-7) with a registered identification design (R-HY-08). (rev. 18 Oct) | points | None | Test registered under R-HY-01 before results are read; design field filled. | VL-01 → H18 |
| R-CH-09 | Should | Every free-throw sequence links any timeout called between the foul and the first attempt, with the calling team (icing flag). (added 18 Oct; was N-CH-01) |  |  | Recomputes from timeouts and free\_throws ordering; 100% of such timeouts linked. | Lands in: free\_throws.preceded\_by\_timeout\_id; free\_throws.icing\_team |
| R-CH-10 | Shall | Reaction catalogue: one row per detected reaction (trigger from the panel list: made basket, long rebound, live-ball turnover, bonus reached, timeout, ball screen, post entry, drive, skip pass, zone look, press, foul trouble, end of clock, scoring run, lineup composition change, hot shooter), response type (counter-substitution, scheme change, set family, tempo change, none), team, latency in s and possessions, plus for each trigger type the baseline rate of the same response in matched moments without the trigger. (added 18 Oct; was N-CH-02) |  |  | Every scheme change, timeout and substitution linked to the nearest preceding trigger or "none"; every lineup composition change (R-MD-29 classes) has a response row; baseline rates per team-season with 95% intervals. | Lands in: reaction\_events (trigger, response, lag\_s, lag\_poss, baseline\_rate); lineup\_responses view |

**Requirements (testable): coach cards and reactions**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CC-01 | Shall | Coach card: tenure at the school, career record, system tags (offense and defense families most used), assistants | years; record; labels | None | Filled for Izzo and every opponent coach | Bios, ST, DF → OS, PR |
| R-CC-02 | Shall | Timeout behaviour: timeouts vs opponent runs (R-MD-17 register definition): lag from the run reaching its threshold to the timeout (game-clock s and possessions), whether a media timeout was due within 60 s, timeouts left at the under-4 media timeout and at the end of each half. (rev. 18 Oct) | s; points; count | None | Recomputes from timeouts, media slots and score\_events for 100% of games (0 differences). | EV-15 → H23 |
| R-CC-03 | Shall | Reactions measured from data: player pulled at the first dead ball after his turnover or defensive breakdown, and within 60 s of game clock (both windows stored; 30 s kept as a sensitivity view); technical fouls; scheme or lineup change after an opponent run; every pull rate compared with the player's substitution hazard in matched moments without the trigger (same period, minutes into the stint, foul count). (rev. 18 Oct) | count; rate | Injuries excluded from the pull rate | Recomputes from substitutions (0 differences with PBP times); report gives observed vs expected pull rate with 95% interval per window. | PBP, DF-05 → CH, CO |
| R-CC-04 | Should | Sideline reactions seen on video (standing, gesturing, talking to an official) logged when the broadcast shows the coach | label; s | Coach not on screen: "unseen" (most of the game) | ≥ 80% agreement with Aldemir on 100 clips (proposal) | Video → CC-03 |
| R-CC-05 | Shall | Head-to-head history: coach vs coach record, sets and schemes used in prior meetings | record; labels | None | Present for every opponent | PBP, OS → PR |
| R-CC-06 | Shall | Foul-trouble decision log: For every player entering foul trouble (R-MD-16): time of the foul, whether he sat at the next dead ball, seconds and possessions sat, re-entry time and situation, fouls committed after re-entry, net points with him on and off. (added 18 Oct; was N-CC-01) |  |  | Rows for 100% of foul-trouble entries; recomputes from fouls and substitutions. | Lands in: foul\_trouble\_decisions |
| R-CC-07 | Shall | Excluded for now, still tracked (MSU staff did not respond, 11 Nov 2026). Timeout purpose: Each timeout carries a purpose code: stop a run, ATO set, rest, ice a free-throw shooter, end-game management, advance-situation set, injury, challenge; inferred from context with a confidence, never from audio alone. Rule type (30, 60, 75 s, media conversion) stored with it. (added 18 Oct; was N-CC-02) |  |  | Every timeout has a purpose code; purpose agrees with a coach label on ≥ 80% of 100 timeouts (proposal). | Lands in: timeouts.purpose, .purpose\_conf |
| R-CC-08 | Should | Bench events include bench personnel physically assisting a player near the boundary, linked to any resulting technical. (added 18 Oct; was N-CC-03) |  |  | Every such technical in PBP has a bench\_events row. | Lands in: bench\_events.event\_type add bench\_assist\_out\_of\_bounds. |
| R-CC-09 | Should | When the head coach is visible on the main camera, store his floor position (m) each second and an out\_of\_coaching\_box event for every continuous stay of >= 3.0 s outside the Rule 1-9 box, with duration (s) and maximum distance outside (m). (added 18 Oct; was N-CC-04) |  |  | Position within 0.50 m median of hand-mapped points on 50 frames; in/out label agrees with labels on >= 90% of 100 clips (proposal); box geometry read from the court config (no hard-coded constant). | Lands in: bench\_events.x\_fc\_m; bench\_events.y\_fc\_m; bench\_events.in\_coaching\_box; bench\_events.dist\_outside\_box\_m; bench\_events.duration\_s |
| R-CC-10 | Should | Each team-game stores bench personnel counts by role (head coach, assistants, trainers, managers, other staff, uniformed non-playing players) with the basis of the count. (added 18 Oct; was N-CC-05) |  |  | Filled or 'unknown' for 100% of processed team-games; video-based counts within +/- 1 person of a hand count on 20 games (proposal). | Lands in: team\_game\_context.bench\_personnel\_counts; team\_game\_context.bench\_personnel\_source |
| R-CC-11 | Should | Conduct gestures (complaint to an official, taunt/stand-over, pointing at an opponent, crowd incitement, celebration) by on-court players are logged from pose with player, target, time and any technical foul within 10 s. Private labels, never published (D22, 19 Oct). (added 18 Oct; was N-CC-06) |  |  | Every PBP technical foul on a player has a linked gesture row or 'not\_visible'; labels agree >= 80% on 100 clips (proposal); no face keypoints used. | Lands in: bench\_events.actor\_on\_court; bench\_events.gesture\_code; bench\_events.target\_type; bench\_events.target\_id; bench\_events.followed\_by\_technical\_event\_id |

## Game understanding: the system as a viewer

The system watches a game the way a coach does: at every second it holds a belief about what is happening and what comes next, and it is graded on how often that belief is right.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-GU-01 | Shall | Belief state every second (definition restored from the tab "Superseded texts (18 Oct)", row R-GU-01): who has the ball, phase (transition, early, half-court, dead), top 3 candidate sets with probabilities, defensive scheme, matchups, probabilities of the next action (pass, shot, drive, turnover), possession value. It starts after R-VL-01. (rev. 18 Oct) | labels; probabilities; points | Replays and cuts: belief carried and marked "not watching" | Same gating. | All layers → GU-02 to GU-04 |
| R-GU-02 | Shall | Surprise per event: how unlikely the belief state found what happened (negative log probability), the measurable version of prediction error (rev. 18 Oct) | bits | None | In each of 10 probability bins, observed frequency within ±5 points of the bin mean (initial value, to calibrate). | GU-01 → HR queue, highlights, CO |
| R-GU-03 | Shall | From the third processed game on (not a data dependency for games 1-2), coach quiz at random paused moments ("who guards X, which set, which defense, what happens next") scored against Aldemir's answers. (rev. 18 Oct) | % correct per question type | None | Score per question type per game and model version; pass mark per type set after game 3 from the measured distribution (D18, 19 Oct). | GU-01 → VA |
| R-GU-04 | Shall | Narration uses only vocabulary-map terms and broadcast phrases (R-MD-31); every numeric claim carries n; unmeasured words ('momentum', 'wanted it more', 'clutch gene') are banned unless defined in config. (rev. 18 Oct) | text; links | None | Automated lint passes on 100% of sentences; analyst or coach review of 50 sentences ≥ 90% 'acceptable'. | GU-01 → VZ, pitch |
| R-GU-05 | Should | Anticipation: predicted pass target 1 s before release, scored against chance (rev. 18 Oct) | % | None | Accuracy above the nearest-teammate baseline with a game-resampled 95% interval excluding 0. | GU-01 → CO, DF |
| R-GU-06 | Should | Rule consistency of the belief: five per team, one ball, clocks that only move forward; violations logged | count | None | 0 unlogged violations | GU-01 → DQ |

## State record and invariants

Added 18 Oct after Aldemir's framing: the system keeps an always-on record of the facts the game cannot run without, and uses the stats as anchors so CV fills in what happens between known events instead of guessing from scratch. Three sensors, each with its own job:

| Sensor | Gives | Resolution | Weakness |
| --- | --- | --- | --- |
| Scoreboard (OCR of the broadcast scorebug) | When: game clock, shot clock, score, fouls, timeouts | 0.1 s under 60 s, else 1 s | Operator mistakes, broadcast lag, hidden during replays and ads |
| Play-by-play / official scorebook | Who and what: shooter, fouler, rebounder, substitutions, foul type | 1 s of game clock | Out of order, wrong credit, missing events (deflections, screens, some fouls) |
| CV | Where and how, plus everything between logged events | per frame (1/60 s) | Occlusion, identity swaps, camera cuts |

Authority order when they disagree (Rule 2-9.13: when a discrepancy is unresolved, the referee accepts the official scorebook): official scorebook (as published in play-by-play and box score) > arena scoreboard > broadcast scorebug. Raw readings are never overwritten; corrections live in separate columns with a reason.

### Principles (agreed by Aldemir 18 Oct)

1. **State and invariants are different things.** State variables are measured, sometimes wrong, and always recorded. Invariants are rules that cannot break; they are checks run on the state. A break means a CV error, a scorer error or an official correction, and goes to the review queue.
2. **The scoreboard is a sensor.** Every shot-clock reset and every score change is an exact event marker, even with no play-by-play.
3. **Play-by-play is a provider, not the truth.** Disagreements with CV are logged; neither side wins by default.
4. **CV keeps what the stats do not log.** CV events with no matching play-by-play event go to a separate unmatched stream and are never discarded.
5. **Every game runs twice: blind, then anchored.** The blind pass uses no play-by-play; the anchored pass uses it. The field-by-field gap is the CV error estimate for that game, and the blind pass is the honest CV score.
6. **No leakage.** Anchored labels are for training and for describing past games; a prediction made at game time t uses only what was known at t.
7. **Replay detection is mandatory.** Broadcast replays show a play again; without detection every replayed event is counted twice.
8. **Points become a per-second value.** The points at the end of each possession anchor an expected-points value for every second of it, so screens, rotations and passes can get credit.

### State record (always recorded)

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-SR-01 | Shall | Clock state every frame: period, game clock, shot clock (or `off`), live/dead ball. | `state_frame` columns | s (0.1 s under 60 s) | Scorebug hidden: the game clock is reckoned from the last reading and graded inferred for at most 3 s (1 s once the last reading is below 60 s), then carried until 30 s, then unknown; the shot clock is inferred for 1 s and carried for 10 s; the running flag is inferred for 2 s; a count with no whistle heard is inferred for 30 s, then carried (config/live\_state/core.yaml: clock\_inferred\_max\_s, clock\_inferred\_max\_last\_minute\_s, clock\_carried\_max\_s, shot\_clock\_inferred\_max\_s, shot\_clock\_carried\_max\_s, running\_flag\_inferred\_max\_s, no\_whistle\_inferred\_max\_s) | Gold-v1 clock labels: 99.5% of sampled clock instants within 0.1 s, shown with the lower bound at 99% on 2,416 instants (one per clock run on twelve games; 808 instants at a bound of 98.5%) | OCR, PBP → all |
| R-SR-02 | Shall | Score state every frame and each score change as an event with frame, team, value. | `state_frame`, `score_events` | points | Official correction later in the game: stored as its own event | Final = box score; every change matched (R-IV-04) | OCR, PBP → engine, value |
| R-SR-03 | Shall | R-SR-03a: Personal fouls per player and team fouls per half (second-half count continues through extra periods, Rule 5-9.4). (split 18 Oct) | `foul_state`, `fouls` | count | NCAA men play two 20-minute halves, not quarters; quarter-style windows are analysis buckets only. Player-control fouls, and team-control fouls that are not loose-ball fouls, award no free throws; loose-ball team-control fouls are bonus-eligible (8-2.1, 10-1 Penalty c) | Counts equal the box score per half; bonus state equals PBP at 100% of fouls. | PBP, OCR → engine (R-PE end-game), FT state |
| R-SR-03b | Shall | Foul type from the same list as R-RF-03. (split 18 Oct) |  |  |  | Counts equal the box score per half; bonus state equals PBP at 100% of fouls. |  |
| R-SR-03c | Shall | Bonus state (none, one-and-one from the 7th, double from the 10th) and fouls to give. Exception text: "Player-control fouls, and team-control fouls that are not loose-ball fouls, award no free throws; loose-ball team-control fouls are bonus-eligible (8-2.1, 10-1 Penalty c)." (split 18 Oct) |  |  |  | Counts equal the box score per half; bonus state equals PBP at 100% of fouls. |  |
| R-SR-04 | Shall | Timeout and review state: game media format; timeouts left per team by length (30 and 60 s in the media format; 75 and 30 s otherwise), caller of each; actual media slot of each media timeout per Rule 5-14.10 (16/12/8/4 or 15/10/5 marks; 30-s pre-mark conversion; first second-half team timeout takes media length; A.R. 5-33); coach's challenge left (Rule 11-4); monitor review in progress. (rev. 18 Oct) | `timeouts`, `reviews` | count, s | Format depends on the media agreement per game: read from PBP | Matches the PBP timeout list (100%); media slots match PBP media timeouts in >= 95% (initial value, to calibrate); the timeout and media invariants (R-IV-10, R-IV-28) pass on 100% of pilot games. | PBP, OCR → game understanding, engine |
| R-SR-05 | Shall | Possession state: team, possession ID, chance ID, phase (half court, transition, throw-in, free throw, jump ball, timeout, review), seconds since change of control, alternating-possession arrow. (with phase values aligned to R-TR-09 (primary, early, half-court) plus throw-in, free throw, jump ball, timeout, review, dead.) (rev. 18 Oct) | `state_second` | s | none | Possession counts within ±1 between teams per half (R-IV-15); phase agrees with R-TR-09 on transition seconds. | CV, PBP, OCR → engine, transition |
| R-SR-06 | Shall | Ball state per frame: control state (team A ball, team B ball, contested, in flight, throw-in pending, dead), ball handler and `ring_contact` on each try, stored as dimensions of `state_segments`. Ball x, y and height (m), `ball_visible` and `ball_inferred` are per-frame observations stored in `ball_states`, never as segments. The per-frame ball state is the as-of view joining both. (rev. 18 Oct) | `state_frame` | m, s | Ball not visible: last-known plus `ball_inferred` | tests of R-MD-02 (control), R-BL-02 (handler), R-BL-01 (position) and R-MB-07 (ring contact) pass; the view equals segments plus `ball_states` on 100% of frames; 0 per-frame position columns in `state_segments`. | CV → events, shot clock check |
| R-SR-07 | Shall | Personnel: the 10 players on court with identity confidence, x, y (m), speed (m/s), acceleration (m/s², after the K03 gate); stint length (s); positions of the two or three officials (Rule 2-1.1.a; crew size from game\_officials); stored in player\_positions, lineup\_stints and official\_positions (as-of views of state\_segments). (rev. 18 Oct) | `positions`, `stints` | m, m/s, m/s², s | Off-screen players carried by frame-exit memory (R-VI) | Identity as R-ID-01; positions as R-CG-03; official position rows per visible second equal crew size. | PBP subs, CV → everything |
| R-SR-08 | Shall | Restart state: dead-ball reason, restart type and spot (throw-in under the basket or at the 28-foot mark per Rule 7-3.2.b as changed in 2025-26, sideline, backcourt; free throws; held ball by arrow). (with "the 8.53 m mark (28 ft)".) (rev. 18 Oct) | `restarts` | m | none | Order matches PBP 100%; spot class as R-DT-19. | CV, PBP → sets (after-timeout and baseline plays) |
| R-SR-09 | Shall | Free-throw state machine as written, with award types per the 2026-27 rules: shooting 2 or 3, and-one 1, one-and-one, double bonus 2, Class A technical 2, Class B technical 1, administrative technical 1 (2 for 10-2.6 and 10-2.7), Flagrant 1 and 2: 2 plus ball. (rev. 18 Oct) | `free_throws`, `state_second` | count, s | Resumption by placing the ball at the shooter's disposal: lane may be empty | 100% of PBP free throws matched; "free throw coming" prediction precision and recall >= 95% (initial value, to calibrate). | PBP, CV, OCR → engine (foul outcomes), player cards |
| R-SR-10 | Shall | Broadcast state every frame: shot type (the 9 classes of R-VI-03) and camera view (R-VI-19), court-visible fraction, court-mapping confidence, `scorebug_visible`. | `state_frame` | %, 0–1 | none | Gold-v1 shot-type labels: 0 missed of the 299 replay segments of six games (≥ 99% replay recall) | CV → quality flags, de-duplication |
| R-SR-11 | Shall | Game situation every second as named flags with thresholds in config: two-for-one window (33-45 s, proposal), last-shot hold, foul-to-extend (trailing, <= 60 s, margin 1-9), foul-up-3 cell (game clock x shot clock), shot clock off, fouls to give per team, bonus status of both teams, foul-trouble flags read from the R-MD-16 table. (rev. 18 Oct) | `state_second` | points, s | none | Flags recompute from state (0 differences); constants live in config (lint: 0 hard-coded); counts per flag per game reported. | Derived → engine end-game policies |
| R-SR-12 | Should | Merged into R-VL-01: Expected points of the current possession every second, anchored on the possession's final points. | `possession_value` | points | none | Calibration: mean expected vs actual per bucket within ±0.05 points | Engine, CV → value, player credit |
| R-SR-13 | Shall | Both passes stored: blind (no play-by-play) and anchored; a per-game diff report field by field. | `state_*` with `pass` column, diff report | % agreement | none | Diff report exists for every processed game | CV, PBP → CV error estimate, run record |
| R-SR-14 | Shall | Unmatched CV events (deflections, screens, hand-offs, tips) kept as their own stream with confidence. | `cv_events_unmatched` | n/a | none | Never zero rows for a full game without a written reason | CV → sets, defense, value |
| R-SR-15 | Shall | Every state field carries source (OCR, PBP, CV, manual), confidence and pass; raw readings immutable, corrections in a separate column with reviewer and reason. | all state tables | n/a | none | Schema check | all → lineage (R-DQ) |
| R-SR-16 | Shall | Record each intermission (half time and before every extra period) as a stoppage row with start and end video time, duration and the teams' return time to the floor. (added 18 Oct; was N-SR-01) | timeouts: allow timeout\_type = intermission (or a new intermissions table: game\_id, kind, start\_ts\_ms, end\_ts\_ms, duration\_s). |  |  | Intermission duration within +/- 2 s of the scoreboard countdown or the video cut times on 100% of processed games; every game has exactly 1 + n\_OT intermission rows. |  |
| R-SR-17 | Shall | Store for every clock start the trigger (throw-in touch, jump-ball tap, free-throw touch, period start) and the delay between the trigger frame and the first frame the clock is seen running. (added 18 Oct; was N-SR-02) | New columns restarts.clock\_start\_trigger (enum) and restarts.clock\_start\_delay\_s (s). |  |  | Trigger correct on >= 95% of clock starts in gold-v1 (proposal); median start delay reported per game in s; delays > 1.0 s flagged as timing-mistake candidates (Rule 5-12). |  |
| R-SR-18 | Shall | Store a running 10-second backcourt count per frame from the start of team control in the backcourt (reset rules per 9-10), and the time each possession reaches the frontcourt. (added 18 Oct; was N-SR-03) | New column state\_frame.backcourt\_count\_s (s, 0.1 s); possessions.frontcourt\_entry\_s (s since control). |  |  | Backcourt count within +/- 0.2 s of a hand-timed count on >= 95% of possessions (proposal); every 10-second violation in PBP has a count >= 10.0 s. |  |
| R-SR-19 | Should | Store the closely-guarded count per touch: seconds the holder spends holding (not dribbling) in the frontcourt with the same defender within 1.83 m. (added 18 Oct; was N-SR-04) | New column touches.closely\_guarded\_hold\_s (s). |  |  | Count within +/- 0.3 s of a hand-timed count on >= 90% of 100 labelled touches (proposal); guard distance from tracking (m). |  |
| R-SR-20 | Shall | Foul trouble per K10 (modified): flag a player with 2 fouls while first-half elapsed ≤ 900 s, 3 fouls while first-half elapsed is > 900 s (the last 300 s of the half), 3 fouls with > 600 s left in the second half, 4 fouls with ≤ 600 s left in the second half or in overtime; thresholds read from config; the 2/4 rule kept as a named view. (added 18 Oct; was N-SR-05) |  |  |  | Flags match the rule on 100% of a 200-row synthetic test; config change re-flags without code change; personal-foul counts equal PBP at 100% of fouls; on-screen foul graphics read as weak labels (R-VI-21) agree on >= 95% of graphics read (from R-MD-16). |  |
| R-SR-21 | Shall | Every state field states its latency profile (provisional and confirmed source, median and 95th-percentile delay) in config/live\_state. | latency profiles | s | Planning values until measured | 100% of state fields have a profile; measured values replace planning values after the pilot games. | Live state → PR-15, PR-11 |
| R-SR-22 | Shall | Every state field has a dropout rule for when its sensor is away: carry with a flag, infer from cues, or unknown. | rule | n/a | None | 100% of state fields have a rule; a seeded scorebug outage gives the stated behaviour. | Live state → every consumer |
| R-SR-23 | Shall | config/live\_state/\*.yaml is the field catalogue of the live state: per field id, source, update timing, latency profile, dropout rule and requirement ids. | catalogue | n/a | None | Every state\_frame and state\_second column that carries game state maps to one catalogue field; bookkeeping columns (row keys, run stamps, pointers to flag and correction rows) are listed with the reason; every field cites existing ids. | Live state → views |
| R-SR-24 | Shall | Every live-state value carries a grade from the ladder confirmed, observed, inferred, carried, imputed, unknown (quarantined is held aside) and its age in seconds; a grade only moves down the ladder, and moves up only on a new observation or a review answer; an inferred value is a claim: the share of inferred values that are right must be at least 0.90, pooled and at every age with at least 200 inferred seconds (the clocks within 1 s: clock\_inferred\_promise; every other field: inferred\_promise; config/live\_state/core.yaml), which is why a value is graded inferred for a short time only (game clock 3 s, 1 s in the last minute of a period; shot clock 1 s; running flag 2 s; counts with no whistle heard 30 s; a clock taken against the held clock stays unconfirmed for 240 s); statistics and training labels read only confirmed and observed values of the anchored pass. | `state_segments`, `state_frame`, `state_second` | grade; s; share | A value held in quarantine is shown as unknown and leaves quarantine only by a new agreeing observation or a review answer | Real-data replay on the 33 broadcasts: inferred clock and shot-clock values within tolerance on >= 90% pooled and at every age, and the same for the running flag, the period, team fouls and timeouts (ACC-LS-H1); 0 stats rows built from carried, imputed or unknown values. | Live state → R-MD-19, panel, stats |
| R-SR-25 | Shall | One game reasoning engine holds what is certain or countable at every instant and hands it to the vision layers as constraints, so pixels never decide what the rules already decide. For each team and time it gives one of three answers and never a silent guess: certain (exactly these five players are on the court), candidates (the five are among these players) or unknown (the rows cannot bound the five). An answer that is not certain says why, and every answer names the play rows it rests on. Score, period, personal and team fouls, timeouts left, possession, arrow, bonus and who has fouled out come from the production state fold only (no second state machine), each value with the transition type, rule and row that set it. A game that fails the game gate (R-DQ-19) gets no output. (Aldemir, 4 Dec 2026) | engine answers per team and time: status, players, candidates, reasons, rows | status; players; rows | Possession is graded inferred where the fold inferred it, and doubt after a possession break; team fouls and bonus are doubt after a technical foul (its class is not in the feed). | Tier 99 on held-out games, games as the unit (R-VA-19, R-VA-20): player minutes within 1 min of the box; the five at the tip equal the box starters; player and team points, fouls, rebounds and turnovers equal the box; the score at every clock reading equals the running score of the rows. The share of game time that is certain is reported beside them, with no bar. A number whose lower end is below 0.99 is shown as not accepted. A game that fails the gate raises an error and gets 0 outputs. | docs/build/STREAM\_F.md → R-ID-03, R-SR-07, R-DT-06, R-ID-17 |
| R-SR-26 | Shall | Between two stops the same ten players are on the court. The game clock is cut into live windows. A window ends at every stop the rows imply: foul, violation, ball out of bounds after a try, timeout, challenge, free throw, period end, and a substitution row itself. A made field goal is not a stop. Inside a window no row lets anyone enter or leave (R-IV-03). Each player has facts from single rows (in, out, and acts: a shot, rebound, assist, steal, block, turnover, foul, free throw or tip jump); where his own facts agree he is on or off, and where they disagree he is open over that stretch and the team answer is candidates. Doubt is stated where the feed is weak: an act within 3 s of the player's own substitution on the wrong side of it; a free throw, foul or violation by a player whose row brings him on at that very stop; a period that starts without a substitution row of a team; fewer than five named at the tip; more than five on by the rows. The order of rows inside one clock reading never changes an answer. | live windows: both line-ups, the two stops, the span, the stint | s; players | A stop with no row and no substitution (ball out of bounds with possession kept, held ball, injury) is not seen: the window is the longest stretch the feed allows. A clock that stands still inside a window is a stop the feed missed. | On development and held-out games, reported with no bar yet: the share of game time with the same ten known; window length at p10, p50, p90, p99; windows per game; games with a line-up break and the team time they leave not certain. A shuffle of the rows inside each second leaves line-ups, windows, state and anchors equal. The tolerance of a substitution row is 3 s (three times the measured keying error of 1.05 s). | docs/build/STREAM\_F.md → R-ID-03, R-ID-21, R-IV-03 |
| R-SR-27 | Shall | Every play row that names a player gives an anchor for the track at that moment: who, what, from when to when, where, and a strength. Strong: the place is known (a try with a feed location, a free throw at the line of the attacked basket, the tip, a block near the blocked try). Medium: on the court at a known moment, place unknown. Weak: substitution rows and technical fouls. A place is given in the court frame (m) and in the rim frame of the named spots. The end each team attacks in each period is read from where its tries lie. An anchor is evidence graded inferred. It is not a locked label; whether it may serve as a prior is a decision of the identity pack. | anchors per game: player, kind, t\_lo, t\_hi, place, strength | s; m | A game with no feed location on its tries has no strong anchor with a place (683 of 8,049 development games). | The tracked shooter at the shot time lies within 1.5 m of the feed location on at least 80% of located shots in two games (milestone M1, proposal); anchors per game with a place and with a feed location are reported on development and held-out games. | docs/build/STREAM\_F.md → R-CG-03, R-DT-04, R-ID-17 |
| R-SR-28 | Shall | The engine checks every observation of the vision layers against what is countable and returns each breach as an alarm row for the switch log: a player not on the court, six on the court for one team, one player in two places, a move faster than the physics limit (R-IV-13), a player on the wrong team, a disqualified player on the court. The reach of a player from his last place is the speed limit times the time away, less when his last speed is known. | alarm rows: class, observation, rule, rows | class; m; s | none | Each of the six classes is raised by a seeded case in the engine tests (tests/reason) and carries the observation and the rows it rests on; 0 alarms are dropped silently. | docs/build/STREAM\_F.md → R-IV-13, R-ID-17, switch log |

### Invariants (checked every frame or event)

| ID | Tier | Invariant | Check | Exceptions | On break | Rule |
| --- | --- | --- | --- | --- | --- | --- |
| R-IV-01 | Shall | Exactly 5 players per team on court during live play; each player on one team; jersey numbers unique per team. (rule references 1-1.1, 3-2.1, 3-2.2, 10-2.6, 1-22.7.b.2, 1-22.7.b.5, 10-2.3.a, 3-6; exception: a team may continue with fewer than five (3-2.2).) Acceptance: Every break goes to identity review; 0 unreviewed breaks per game. (rev. 18 Oct) | count per frame | Off-screen = `not_seen`, not absent; injury or blood exit | Identity review | 3-4, 3-6 |
| R-IV-02 | Shall | Two or three officials on court (Rule 2-1.1.a); three expected in D-I; two-official games set in the games registry; a crew-size change mid-game is logged. Acceptance: Invariant reads constants.officials\_on\_court\_allowed = \[2, 3\]; 0 unreviewed breaks per game. (rev. 18 Oct) | count | Official injured or replaced | Detection review | 2-1 |
| R-IV-03 | Shall | Substitutions only during dead balls; a player with 5 fouls never re-enters. ("5 fouls" means personal plus Class A technical fouls; also three Flagrant 1 fouls disqualify (4-12.1). Rules 3-6.1, 3-6.2, 4-12.1, 4-12.5, 2-8.3, 4-14.2.e, 10-1 Penalty.) Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | PBP subs vs ball state | none | PBP or identity review | 3-6, 10 |
| R-IV-04 | Shall | Each score change is +1, +2 or +3; a free throw is +1; final scoreboard = play-by-play sum = box score. (add own-basket credit (2 points to the opponent, no player credit, 5-1.4.a); rules 5-1.2-5-1.4, 5-1.13, 9-15 Penalty, 2-9.13, 2-9.17.) Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | per event and per game | Official correction (R-SB) | Scoreboard review (R-SB-03) | 5 |
| R-IV-05 | Shall | Game clock never goes up within a period except as a logged correction (Rule 5-12) with old and new values and the affected window. Acceptance: Every upward step has a state\_corrections row (Louisville 4:06 -> 4:07 is one); 0 unlogged upward steps. (rev. 18 Oct) | per frame | Official timing correction or replay review: allowed jump up, flagged `official_clock_correction` | Clock review | 5-12, 11-2 |
| R-IV-06 | Shall | Game clock stops after a made field goal with 59.9 s or less left in the second half or any extra period; otherwise it keeps running after a made field goal. | event + clock | Timeout or foul at the same moment | Clock review | 2-10.12 |
| R-IV-07 | Shall | Shot clock ≤ 30 s and resets only on listed events; the detailed checks are R-IV-18 (start), R-IV-19 (flat 20 s), R-IV-20 (20 s or more), R-IV-21 (no reset) and R-IV-22 (off and reactivation). Every reset read on the scoreboard must map to an event. | per reset | One working shot clock allowed (Rule 1-19, 2025-26) | Unexplained reset → review | 2-11.6, 2-11.8 |
| R-IV-08 | Shall | After a made field goal or a made last free throw, the other team gets the ball; after a defensive rebound or turnover, control switches; jump ball only at the start of the game and extra periods, later held balls follow the arrow, which flips after each use. (with: "made last free throw for a personal foul"; "the second half starts with an arrow throw-in at the division line (6-3.6)"; rules 6-2.1, 6-3.2, 6-3.4, 6-3.6, 6-4.1, 7-3.1.c, 7-4.6.a, 8-6.1, 8-7, 4-9.3.) Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | per possession | Technical or flagrant awards (shots plus ball) | Possession review | 4, 6 |
| R-IV-09 | Shall | Team fouls never go down within a half except logged corrections; reset only at the start of the second half (extra periods continue it, 5-9.4); bonus at the 7th, double bonus at the 10th. Rules 8-2.1-8-2.3, 10-1 Penalty c, d.3, 2-9.11, 5-9.4, 5-7.6; A.R. 11-32. Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | per foul | Flagrant reviewed from the first half counts to the first half (2026-27 interpretation A.R. 11-32) | Foul review | 2-9.11, 4 |
| R-IV-10 | Shall | Timeouts left never go below 0 and never go up except at the start of an extra period; allotment per media format: >= 3 media timeouts per half -> three 30-s and one 60-s per team per game, at most two 30-s carried into the second half, one extra 30-s per extra period (5-14.10.a, b, f); fewer than 3 media timeouts or none -> four 75-s and two 30-s, one extra 75-s per extra period (5-14.8, 5-14.9). Acceptance: 0 unreviewed breaks; passes on 100% of pilot games. (rev. 18 Oct) | per timeout | Unsuccessful challenge costs a timeout | Timeout review | 5-13, 5-14 |
| R-IV-11 | Shall | During free throws the game clock does not run; at most 6 players on the lane (4 opponents, 2 teammates of the shooter); the lowest lane spaces stay empty; the number of attempts matches the award. (rules 8-4.4, 8-4.4.a, 8-4.5, 8-4.8, 8-5.1, 8-5.2, 9-1.1, 5-10.2.c, 10-1 Penalty b-e.) Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | per FT sequence | Resumption-of-play procedure | FT review | 8 |
| R-IV-12 | Shall | A made 3 means the shooter's last floor contact was behind the arc's outside edge (6.7501 m; 6.6008 m in the corners; the line itself is a two-point area, config/named\_spots.yaml). | CV foot location vs board value | Official review changes 3 to 2 | Value review | 1-7, 5-1 |
| R-IV-13 | Shall | Physics checks on filtered tracks from the shared config key physics.\*: hard speed limit 10.0 m/s over >= 0.3 s windows (break); soft speed limit 9.0 m/s (review flag for identity swaps); \|acceleration\| <= 12 m/s² over >= 0.5 s windows (flag only), tightened to 8.0 m/s² once the measured acceleration sigma is <= 1.0 m/s²; ball handler within 1.5 m of the ball while in control; one ball position per frame; every player and ball position inside the court + 2.0 m (\|x\| <= 9.62 m, -3.61 <= y <= 29.06 m, ball height 0-15 m; decision 10, 23 Oct) and ball height within its physical range. Breaks are flags, not quarantines, until calibrated. Acceptance: False-break rate <= 1 per 1,000 player-seconds on hand-checked clips; 0 unreviewed breaks per game; one key read by R-DQ-02, R-EN-03 and R-DT-08 (unit test). (rev. 18 Oct) | per frame | Camera cut or mapping failure | Identity-swap or mapping review | n/a |
| R-IV-14 | Should | 10-second backcourt count; no return to the backcourt with team control. (consider Shall once frontcourt status (R-MD-26) is stored.) Acceptance: 0 unreviewed breaks. (rev. 18 Oct) | per possession | Rebound and jump-ball start rules (9-10) | Possession review | 9-10, 9-12 |
| R-IV-15 | Shall | Box consistency: team totals = sum of players; possessions of the two teams differ by ≤ 1 per half (possessions per side are counted from the state: every rise of the possession count, by the side in possession after it, not from changes of side). | per game | End-of-half possessions | Data review | n/a |
| R-IV-16 | Shall | Halves start at 20:00, extra periods at 5:00. | per period | none | OCR review | 5-6, 5-9 |
| R-IV-17 | Shall | Invariants run on state\_transitions and state\_segments (event level); frame-level checks are limited to physics and court bounds. K09 addition: three integrity invariants on state\_segments: (a) no overlap; (b) no gap; (c) zero-length segments are not stored; severity quarantine. Acceptance: Full invariant check < 60 s per game per pass on a laptop. (added 18 Oct; was N-IV-01) | Lands in: config/invariants.yaml (evaluated\_on field) |  |  |  |
| R-IV-18 | Shall | Shot-clock full value is 30 s and it starts only when a throw-in is legally touched inbounds, a team gains initial control after a jump ball or an unsuccessful try, or team control changes. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_frame; on break: human\_review (added 18 Oct; was N-IV-02) | Lands in: config/invariants.yaml; tables: state\_frame, restarts |  |  |  |
| R-IV-19 | Shall | After an offensive rebound in the frontcourt off a try (or pass or deflection) that touched the ring or flange, the shot clock shows exactly 20 s, even if more or less time remained. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_reset; on break: human\_review (added 18 Oct; was N-IV-03) | Lands in: config/invariants.yaml; tables: restarts, state\_frame, shots |  |  |  |
| R-IV-20 | Shall | Defensive foul or kicked/fisted ball with a frontcourt throw-in (before any ring contact): shot clock = max(20, time remaining). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_reset; on break: human\_review (added 18 Oct; was N-IV-04) | Lands in: config/invariants.yaml; tables: restarts |  |  |  |
| R-IV-21 | Shall | No-reset situations keep the unexpired shot-clock time (ball out of bounds off the defence, injury, end of a timeout, arrow favours the team in control, inadvertent whistle with control, technical on the team in control, etc.). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_restart; on break: human\_review (added 18 Oct; was N-IV-05) | Lands in: config/invariants.yaml; tables: restarts |  |  |  |
| R-IV-22 | Shall | When on, the shot clock never shows more than the game clock; it is turned off when a reset would exceed the game clock, and reactivated at 20 s for 2-11.6.d situations. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_frame; on break: flag (added 18 Oct; was N-IV-06) | Lands in: config/invariants.yaml; tables: state\_frame |  |  |  |
| R-IV-23 | Shall | A shot-clock violation requires that the try was not released before the horn, or was released and then did not touch the ring or flange or enter the basket. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_event; on break: human\_review (added 18 Oct; was N-IV-07) | Lands in: config/invariants.yaml; tables: events, made\_basket\_events, shots |  |  |  |
| R-IV-24 | Shall | Free-throw award matches the foul and the team-foul count: common foul before the 7th team foul -> no free throws (throw-in); 7th-9th -> one-and-one; 10th+ -> two; player-control and non-loose-ball team-control fouls -> no free throws; loose-ball team-control fouls are bonus-eligible. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_foul; on break: human\_review (added 18 Oct; was N-IV-08) | Lands in: config/invariants.yaml; tables: free\_throws, foul\_state, events |  |  |  |
| R-IV-25 | Shall | Shooting-foul awards: made try -> 1 (and-one); missed 2-point try -> 2; missed 3-point try -> 3; flagrant -> 2 plus the ball; Class A technical -> 2; Class B technical -> 1; administrative technical -> 1 (2 for 10-2.6 and 10-2.7); technical free throws by one designated player. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_ft\_sequence; on break: human\_review (added 18 Oct; was N-IV-09) | Lands in: config/invariants.yaml; tables: free\_throws |  |  |  |
| R-IV-26 | Shall | What follows the last free throw: missed last FT for a personal foul -> ball live (rebound); made -> opponent throw-in from the end line; technical -> point of interruption; flagrant -> shooting team throw-in at the designated spot. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_ft\_sequence; on break: human\_review (added 18 Oct; was N-IV-10) | Lands in: config/invariants.yaml; tables: free\_throws, restarts, state\_frame |  |  |  |
| R-IV-27 | Shall | Disqualification: a player is disqualified at the 5th foul (personal + Class A technical) or the 3rd Flagrant 1; ejected for a Flagrant 2, two Class A technicals, one Class A + two Class B, or three Class B technicals; must be replaced within 20 s. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_foul; on break: human\_review (added 18 Oct; was N-IV-11) | Lands in: config/invariants.yaml; tables: foul\_state, state\_frame, timeouts |  |  |  |
| R-IV-28 | Shall | Media timeouts (16/12/8/4 or 15/10/5 format): at most one per mark per half, taken at the first dead ball at or after the mark; a timeout, review or challenge creating a dead ball within 30 s before a mark becomes that media timeout; the first team timeout of the second half takes the media length; a missed mark is taken at the next dead ball and the following mark only after the clock has properly started (A.R. 5-33). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_half; on break: flag (added 18 Oct; was N-IV-12) | Lands in: config/invariants.yaml; tables: timeouts |  |  |  |
| R-IV-29 | Shall | Coach's challenge: one per team per game; a second only after the first is overturned; a legal timeout is needed; an unsuccessful challenge costs that timeout; only out of bounds (any time), goaltending/basket interference and restricted-area calls (until the last two minutes of regulation). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_review; on break: flag (added 18 Oct; was N-IV-13) | Lands in: config/invariants.yaml; tables: reviews, timeouts |  |  |  |
| R-IV-30 | Shall | Throw-in: released within 5 s of disposal; designated spot 3 ft wide; after a score the thrower may run the end line. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_restart; on break: flag (added 18 Oct; was N-IV-14) | Lands in: config/invariants.yaml; tables: restarts |  |  |  |
| R-IV-31 | Shall | Throw-in spot after a frontcourt stoppage with the offence keeping the ball: end line 3 ft outside the lane line or the sideline 28-ft mark (Rule 7-3.2.b as changed in 2025-26); defence-caused out of bounds: spot where the ball went out. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_restart; on break: flag (added 18 Oct; was N-IV-15) | Lands in: config/invariants.yaml; tables: restarts |  |  |  |
| R-IV-32 | Shall | Possession arrow: set to the team that did not gain control of the opening jump; flips each time an alternating-possession throw-in ends; reversed in direction (not in team) at half time; the second half starts with the arrow team at the division line opposite the scorers' table. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_game; on break: human\_review (added 18 Oct; was N-IV-16) | Lands in: config/invariants.yaml; tables: restarts, state\_frame |  |  |  |
| R-IV-33 | Shall | Extra periods: 5 min each, no change of baskets, 1-minute intermission, started by a jump ball; team fouls carry from the second half. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_period; on break: human\_review (added 18 Oct; was N-IV-17) | Lands in: config/invariants.yaml; tables: state\_frame, restarts, foul\_state |  |  |  |
| R-IV-34 | Shall | Teams change baskets at half time. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_game; on break: human\_review (added 18 Oct; was N-IV-18) | Lands in: config/invariants.yaml; tables: state\_frame |  |  |  |
| R-IV-35 | Shall | Game clock shows tenths under one minute; in the last 59.9 s at least 0.3 s comes off on any legal touch followed by an immediate stop; with 0.3 s or less on the game or shot clock at a throw-in or free throw, a score can only come from a tap. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_event; on break: human\_review (added 18 Oct; was N-IV-19) | Lands in: config/invariants.yaml; tables: state\_frame, made\_basket\_events, scoreboard\_ocr |  |  |  |
| R-IV-36 | Shall | A goal at the end of a period counts only if the try was released before the game clock read zeros (red light / horn when the clock is not visible); a try in flight ends the period when the try ends. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_make; on break: human\_review (added 18 Oct; was N-IV-20) | Lands in: config/invariants.yaml; tables: made\_basket\_events, reviews |  |  |  |
| R-IV-37 | Shall | Points without the ball going through: goaltending or basket interference by the defence awards 1 (free throw, plus Class B technical), 2 or 3; a violation at a team's own basket awards no points; illegal assistance to block a try awards the try's points. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_event; on break: human\_review (added 18 Oct; was N-IV-21) | Lands in: config/invariants.yaml; tables: score\_events, made\_basket\_events |  |  |  |
| R-IV-38 | Shall | Timing corrections are made within the half (or extra period) of the mistake and never carried over; shot-clock corrections only within the same shot-clock period. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_review; on break: flag (added 18 Oct; was N-IV-22) | Lands in: config/invariants.yaml; tables: reviews, state\_corrections |  |  |  |
| R-IV-39 | Shall | No timeout is granted to the opponents of the throw-in team after the throw-in starts, during an interrupted dribble, or (except at a dead ball) without player control by the requesting team; none before the opening jump ends; none in the last two minutes until review results are reported (except a challenge timeout). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_timeout; on break: flag (added 18 Oct; was N-IV-23) | Lands in: config/invariants.yaml; tables: timeouts, state\_frame |  |  |  |
| R-IV-40 | Shall | A score change on the board happens only while the ball is dead after a goal or free throw, during a review or timeout correction, or for a goal released before the horn; never in the middle of live play without a goal. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_event; on break: human\_review (added 18 Oct; was N-IV-24) | Lands in: config/invariants.yaml; tables: score\_events, state\_frame |  |  |  |
| R-IV-41 | Shall | Double and simultaneous personal fouls award no free throws (both charged; team fouls count); play resumes at the point of interruption, unless exactly one of the fouls is flagrant. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_foul; on break: flag (added 18 Oct; was N-IV-25) | Lands in: config/invariants.yaml; tables: free\_throws, foul\_state, restarts |  |  |  |
| R-IV-42 | Should | Officials' scorebook authority: when sources disagree and the discrepancy is unresolved, the official scorebook (as published in PBP and the box score) wins over the arena board, which wins over the broadcast scorebug. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_game; on break: human\_review (added 18 Oct; was N-IV-26) | Lands in: config/invariants.yaml; tables: score\_events, scoreboard\_flags, state\_corrections |  |  |  |
| R-IV-43 | Shall | Free-thrower releases within 10 s of disposal; lane players may not enter early; the shooter stays behind the line and in the semicircle until the ball touches the ring, flange or backboard. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_ft\_attempt; on break: flag (added 18 Oct; was N-IV-27) | Lands in: config/invariants.yaml; tables: free\_throws |  |  |  |
| R-IV-44 | Shall | Closely guarded: a frontcourt player holding (not dribbling) the ball, guarded within 6 ft (1.83 m) by the same opponent, may not hold it for 5 s. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_touch; on break: flag (added 18 Oct; was N-IV-28) | Lands in: config/invariants.yaml; tables: events, tracks |  |  |  |
| R-IV-45 | Should | Three seconds in the lane: no offensive player stays in the frontcourt lane more than 3 consecutive seconds while his team controls the ball (not during a throw-in; count suspended on a move to shoot). Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_frame; on break: flag (added 18 Oct; was N-IV-29) | Lands in: config/invariants.yaml; tables: tracks, state\_frame |  |  |  |
| R-IV-46 | Shall | Free-throw substitutions: an entering player may not replace the free-thrower; during multiple free throws for personal fouls, substitutes enter only before the final attempt (or after it is made); for technical or flagrant free throws, before the first or after the last. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_ft\_sequence; on break: flag (added 18 Oct; was N-IV-30) | Lands in: config/invariants.yaml; tables: free\_throws, events |  |  |  |
| R-IV-47 | Shall | No substitutions while the clock is stopped after a made field goal in the last 59.9 s of the second half or an extra period, except those the rules permit; a withdrawn player re-enters only after the clock has properly started. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_event; on break: flag (added 18 Oct; was N-IV-31) | Lands in: config/invariants.yaml; tables: events, state\_frame |  |  |  |
| R-IV-48 | Shall | Lane spaces for free throws: first space above each block for opponents of the shooter, second for teammates, third for opponents; no teammate in the spaces nearest the basket. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_ft\_attempt; on break: flag (added 18 Oct; was N-IV-32) | Lands in: config/invariants.yaml; tables: free\_throws |  |  |  |
| R-IV-49 | Shall | Score of a forfeited game is recorded 2-0 unless 30 minutes of playing time were completed (then the score stands); a team with a single player forfeits unless both can still win. Acceptance: 0 unreviewed breaks per game on both pilot games; scope per\_game; on break: quarantine (added 18 Oct; was N-IV-33) | Lands in: config/invariants.yaml; tables: games, score\_events |  |  |  |

### R-RL Rules edition per game

| ID | Tier | Invariant | Check | Exceptions | On break | Rule |
| --- | --- | --- | --- | --- | --- | --- |
| R-RL-01 | Shall | Every game row carries a rules\_edition\_id that points to a versioned rules configuration (config/rules\_ncaa\_men\_\<season>.yaml) holding every rule-derived constant (clock lengths, shot-clock values, foul limits, timeout allotments, court marks, challenge rules) with its rule citation; every check and simulation reads constants from that edition only. Acceptance: 100% of games have a rules\_edition\_id; a test changes one constant in a copy of the edition and every dependent check changes result; 0 rule constants hard-coded in code (grep test). (added 18 Oct; was N-RL-01) | Lands in: New config files config/rules\_ncaa\_men\_\<season>.yaml (merge of court\_ncaa\_men.yaml constants and invariants.yaml constants); new column games.rules\_edition\_id. |  |  |  |
| R-RL-02 | Shall | The rules edition of a game is the record of config/vocab/rules\_edition.yaml whose season window (1 July - 30 June, our convention) contains the local tip date; a game outside every window gets rules\_edition\_id = unknown and every rule-derived check is skipped and flagged. Acceptance: 100% of registered games carry an edition or "unknown"; a 2014-15 game resolves to the 35-s-shot-clock edition or "unknown", never to 2026-27; unit test on boundary dates. (added 18 Oct; was N-RL-02) | Lands in: games.rules\_edition\_id; config/vocab/rules\_edition.yaml |  |  |  |

### Scoreboard and scorer errors

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-SB-01 | Shall | Detect these discrepancy types: (a) score change with no make seen (camera on court); (b) make seen with no score change inside the lag window; (c) wrong value (CV 3, board +2); (d) wrong team; (e) double count; (f) late update beyond the window; (g) game clock not started or stopped; (h) shot clock not reset or reset wrong; (i) later correction (board changes during a review or timeout); (j) broadcast scorebug lagging the arena board. (type (j) scorebug lag measured by R-SB-03.) (rev. 18 Oct) | `scoreboard_flags` | s, points | Camera off court: flag `not_seen`, not a break | 100% of seeded types (a)-(i) detected; type (j) lag distribution reported per game; false-flag rate on a clean game <= 1 per half (initial value, to calibrate). | OCR, CV, PBP → review queue |
| R-SB-02 | Shall | Each flag gets one review answer: `scoreboard_malfunction`, `scorebug_lag`, `official_correction`, `cv_miss`, `cv_false_positive`, `pbp_error`, `unresolved`; reviewer, time and reason recorded; the corrected value in its own column. | review labels | n/a | none | No flag left without an answer before a game enters training | Review → run record, training set |
| R-SB-03 | Shall | Measure the scorebug lag after made baskets for every game and every scorebug field (distribution in s); the make-detection window starts at 4.0 s (measured lag 1.50-2.60 s, n = 10) and is re-set after each game to the per-field 99th percentile + 1.0 s, never below 3.0 s; capped at 15 s for the score; the team-foul display gets its own cap from its measured p99 (config/live\_state/core.yaml): the bug shows a team foul a median 7 s, p95 31 s, p99 41 s after the play-by-play foul second (n = 566, 33 broadcasts), so its window starts at 42 s (p99 + 1.0 s) and is re-set per game by the same rule; scorebug against play-by-play comparisons use a ±1 s game-clock window (the play-by-play clock is whole seconds), and disagreements outside it go to review with the nearest-change distance (owner decision 14 of 11 Nov 2026). (rev. 18 Oct) | lag table | s | none | >= 99% of matched makes fall inside the window; 0 makes missed for window reasons on the pilot games; window and lag quantiles per field in the run record. | OCR, CV → R-SB-01 window |
| R-SB-04 | Shall | Per-game counts of each discrepancy class in the run record; a game with more than 3 unresolved flags stays out of engine training until reviewed. (rev. 18 Oct) | run record | count | none | 0 games with > 3 unresolved flags in any training manifest. | → R-DQ quarantine |

### Made-basket detection (double verified)

A made basket is judged from five cues. Vision: (1) the ball passes downward through the rim cylinder (rim height 3.05 m, inner diameter 45.72 cm); (2) the net moves sharply and the ball is seen inside or below the net. Scoreboard: (3) the score changes inside the lag window. Stats: (4) a made shot in the play-by-play at the matching game-clock second. Context (never decisive): (5) clock stop under 59.9 s, the other team inbounding from the baseline, crowd audio.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-MB-01 | Shall | Confirmed make = scoreboard or play-by-play AND at least one vision cue; vision-only make (blind pass) = both vision cues; anything else is flagged. Each make stores every cue with its frame and confidence. (rev. 18 Oct) | `made_basket_events` | frame, 0–1 | Camera cut at the moment: `not_seen`, confirmed by scoreboard and play-by-play only | 100% of makes store every cue with frame and confidence; fused results meet R-MB-02/03/04 on gold-v1 and the 3 test games. | CV, OCR, PBP → score state, shots, value |
| R-MB-02 | Shall | Fused make detection precision and recall ≥ 99.5% against the official play-by-play (proposal to calibrate). | metric | % | none | Run record per game | → gate |
| R-MB-03 | Shall | Blind-pass (vision only) make recall ≥ 97% at precision ≥ 98% where the rim is visible (proposal). | metric | % | Rim not visible | Run record | → gate, CV error estimate |
| R-MB-04 | Shall | Make frame within +/- 2 frames of the hand label at the file's frame rate (+/- 0.067 s at 29.97 fps; +/- 0.033 s at 59.94 fps) on >= 95% of makes, and within +/- 1 frame on >= 80% (stretch, initial value); 2 vs 3 agreement with PBP >= 99%. (rev. 18 Oct) | metric | frames, % | none | Measured on all makes of the three core games and the source-tier replay against a hand label that is itself +/- 1 frame. | → timing, value |
| R-MB-05 | Shall | Edge cases labelled and tested: goaltending and basket interference (counts without going through, or cancelled), basket waved off (foul before the try, offensive foul, shot-clock or period horn before release), ball stuck on the rim (held ball), ball up through the net (violation), in-and-out, tip-ins and putbacks, dunks and alley-oops (ball held through the rim), and-ones (make plus free throw pending), replay or coach's challenge reversals. | edge-case set | count | none | Each case in the test set at least once; results per case in the run record | CV, PBP → R-MB-01 |
| R-MB-06 | Shall | For shots at the end of a period or shot clock, the release frame is compared with the clock; agreement with the official result ≥ 99% (proposal). | release time | s (±0.1) | Clock not visible | Buzzer-shot subset | CV, OCR → events |
| R-MB-07 | Shall | Every missed try records `ring_contact` (yes, no, unknown), because the 20-second reset after an offensive rebound needs the try to touch the ring; air balls do not reset. | `shots` | n/a | Not visible: unknown, then inferred from the shot-clock reset | Matches shot-clock behaviour (R-IV-07) | CV, OCR → shot clock check, chances |
| R-MB-08 | Should | Label own-basket goals as an edge case of made-basket detection, with the team credited and the player who touched it last. (added 18 Oct; was N-MB-01) | made\_basket\_events.edge\_case: add wrong\_basket\_goal; score\_events.event\_kind value own\_basket. |  |  | Edge case present in the MB test set; credited team equals PBP on 100% of cases. |  |

**State machine and clock map rows (from inbox 010, Mac session, 19 Oct).** Tested on the UConn and Louisville games: 0 untyped transitions, 0 segment breaks, the per-frame view equals the reference, and the blind scorebug agrees on score 68/68 and 71/72 within ±1 s; the remaining 7 breaks are gaps in the CollegeBasketballData.com play-by-play. Runner IDs kept in the last column.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Runner ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-SY-18 | Shall | Play-by-play rows inside one game-clock second are ordered by the canonical rule in `config/state_machine.yaml` (ORD-03: score total, then event logic), never by source order. | ordered events | n/a | none | Both pilot games: 0 free-throw trips out of order; lineup equals the source on-floor list at every instant start; 0 fold breaks except documented play-by-play gaps | new-SY-10 |
| R-SY-19 | Shall | Transitions the play-by-play implies but does not record (throw-in completed T15, timeout ends T26, half time T21, second-half arrow start T01) are written with `dq = inferred`, never left out. | `state_transitions` | n/a | none | Every flow-state change in a pbp\_only pass explained by a typed transition; inferred share reported per game (pilot 18–19%) | new-SY-11 |
| R-MD-34 | Shall | The clock map is built from scorebug anchors at ≥ 1 Hz plus play-by-play stoppages; a stretch never spans a video cut. | `clock_map` | s | none | ≥ 95% of video seconds inside a period classed running or stopped; clock error ≤ 0.5 s on 95% of held-out anchors | new-MD-20 |
| R-SB-05 | Should | The scorebug team-foul display caps at 10; checks compare against min(fold value, 10). | check rule | count | none | No team-foul disagreement flagged above 10 | new-SB-05 |
| R-SB-03 (tighten, proposal) | Shall | Merged into R-SB-03 (2026-11-20, owner decision 14 of 11 Nov 2026): Scorebug vs play-by-play comparisons use a ±1 s game-clock window (play-by-play clock is whole seconds). | check rule | s | Stopped-clock instants | Disagreements outside the window go to review with the nearest-change distance (pilot: 6 open) | R-SB-03 |

Answered 19 Oct (decisions\_d01\_d45\_ab.md E1-E3: T00, T26 and S4 approved; restricted\_area\_radius\_m 1.270 m; CBBD challenge rows logged and a report drafted). Was open from inbox 010: (1) approve T00, T26 and flow state S4 as additions; (2) update `restricted_area_radius_m` in `config/invariants.yaml` from 1.22 to 1.270 m per K25; (3) the CollegeBasketballData.com challenge rows say "Stands" with text "Overturned": report to the provider or only log.

## Possession start, sides and mismatches

Added 19 Oct from Aldemir: for every offensive and defensive possession, record where it started, which side it went to, the first pass, the first dribble and the starting positions; and cover mismatches fully. Mismatches already exist in parts (switch mismatch M-DEF-072, transition cross-matches M-TRN-054, hunting M-PLAY-065 and M-COACH-074, mismatch possessions M-SIT-086); this section adds what those miss: every cause, more dimensions than height and speed, how fast the offense attacks it and how the defense fixes it.

**Side convention.** Sides are read from the offense's view, facing the rim it attacks: left (x < −b), middle (|x| ≤ b), right (x > b), with b the registry parameter possession\_side\_band\_m (initial 1.83 m, to calibrate), distinct from the player side label of config/named\_spots.yaml (middle if |x| < 0.30 m) and from strong and weak side (0.9 m dead band). Each record also carries absolute tags: near or far sideline relative to the main camera (scorer's-table side), own-bench or opponent-bench side, and the student-section end, because the near side is better seen and the bench side may matter.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-PS-01 | Shall | Start record per possession and per chance: start cause (made FG, made last FT, defensive rebound, live-ball or dead-ball turnover, offensive rebound for a chance, jump ball or arrow, period start, after-timeout, sideline or baseline throw-in), ball position and side at control, game and shot clock at control, both lineups. | `possession_starts` | m, s | Control point off-screen: last-seen position, flag `start_inferred` | Every possession and chance has exactly one start row; causes match play-by-play on both pilot games | CV, PBP, scorebug → transition, sets, engine |
| R-PS-02 | Shall | Position snapshots of all 10 players at five anchors: control gained, frontcourt entry (half-court crossing or frontcourt control), initiation (handler below 2 m/s inside y = 9 m, as in the alignment row), first pass and first dribble. | `start_snapshots` | m | Players off-screen carried by frame-exit memory with their error | Snapshot positions within the court-mapping gate error on gold-v1 | CV → alignments, sets, defense |
| R-PS-03 | Shall | Advance: who brought the ball up, by dribble or pass, crossing side and x, time from control to crossing, pick-up point class of the first defender (M-DEF-080). | `possession_starts` | s, m | Frontcourt starts (offensive rebound, frontcourt throw-in) | Crossing time within ±0.3 s of hand labels on 90% of possessions (as R-TR-20) | CV → transition, pace, press |
| R-PS-04 | Shall | First pass of each chance: passer, receiver, from and to position and spot, side change yes or no, pass type (wing entry, slot, corner, post, high post, reversal, skip, hand-off, ahead), time since chance start, shot clock at the pass, receiver's nearest-defender distance at the catch. | `first_actions` | s, m | No pass before the shot or turnover: `none` | Passer and receiver correct on 95% of gold-v1 chances; type agreement ≥ 85% (proposal) | CV, PBP → sets, playmaking |
| R-PS-05 | Shall | First dribble after the first frontcourt catch: who, where, direction (to the middle or to the baseline or sideline; left or right), whether it becomes a drive, and the on-ball defender's stance direction. Hand used and forcing direction: R-PS-19. | `first_actions` | m, ° | Catch-and-shoot or catch-and-pass: `none` | Direction agreement ≥ 90% vs hand labels (proposal) | CV → drives, defense |
| R-PS-06 | Shall | First action of each chance: type (ball screen, hand-off, post touch, cut, drive, isolation), side, time from initiation to the first action, shot clock at the first action. | `first_actions` | s | Transition chances with a shot before any action | Type agreement ≥ 85% on gold-v1 (proposal) | CV → sets, play types |
| R-PS-07 | Shall | Side flow per chance: start side, sequence of sides visited, number of side changes (ball crosses the middle band), side of the shot or end, flag `flipped` when the shot side differs from the entry side, time spent on each side. | `side_flow` | count, s | none | Side sequence matches hand labels on 90% of gold-v1 chances | CV → spacing, defense rotations, sets |
| R-PS-08 | Should | Side preference: share of entries left vs right per team, handler, half, opponent scheme and score state, with 95% interval; tested against the defense's forcing direction and the handler's dominant hand. | report | % | Below the K12 sample threshold: descriptive only | Interval reported; minimum sample from the registry | → scouting, hypothesis candidates |
| R-PS-09 | Shall | Defense at the start: scheme at the start (man, zone, press, match-up), initial matchup assignment, who guards the initiator, cross-match flag at the start (M-TRN-054). | `possession_starts` | n/a | Scheme unknown in the first 2 s: `forming` | Assignment agreement with hand labels ≥ 90% on gold-v1 (proposal) | CV → defense, mismatches |
| R-PS-10 | Should | Possession and chance end record mirrors the start: end cause, side, spot, who ended it, shot clock left; a start × end matrix per team. | `possession_ends` | m, s | none | Every possession has one end row | CV, PBP → engine, value |
| R-MX-01 | Shall | Mismatch state every second for each of the 5 offensive players against his current defender. Height, top speed (season 95th percentile), weight, defender personal fouls, defender load in the last 60 s; reach and skill gaps in R-MX-07. Each threshold is a registry parameter (R-CX-29). | `mismatch_state` | cm, m/s, kg, count | Missing card fields: `unknown`, never imputed silently | Fields present for every on-court second of both pilot games | Player cards, CV, PBP → engine L2, sets, defense |
| R-MX-02 | Shall | Mismatch cause: switch, transition cross-match, scramble after an offensive rebound, help rotation, zone seam, substitution, hunted (offense forced it). | `mismatch_events` | n/a | Several causes: all kept | Cause agreement ≥ 85% with hand labels (proposal) | CV → R-MX-03, coaching |
| R-MX-03 | Shall | Exploitation: whether the offense attacked the mismatch within T s (registry, initial 3.0 s, as in M-PLAY-065), how (isolation, post entry, re-screen, drive), time to attack, and the result (points, shot quality, foul drawn). | `mismatch_events` | s, points | Mismatch ends before any touch | Every mismatch event has an outcome | CV, PBP → value, scouting |
| R-MX-04 | Shall | Correction: how the defense fixed it (scram switch, double team, fronting, help shading, timeout or substitution, none) and the time to fix; mismatch duration. | `mismatch_events` | s | none | Duration within 0.5 s of hand labels on 80% (proposal) | CV → defense, coaching |
| R-MX-05 | Shall | Mismatch at the shot: height and speed gaps between the shooter and his contester at release. | `shots` | cm, m/s | No contester: `open` | Present on every tracked shot | CV → shot quality |
| R-MX-06 | Should | Pre-game mismatch map: predicted who-guards-whom from player cards and expected lineups, with each pair's gaps; checked against the observed assignments after the game. | `pregame_matchups` | cm, m/s | Unknown lineups | Predicted vs observed assignment agreement (hit rate) reported after each game, with each MSU player's assignment history (from R-OS-04) | Cards → engine L2, pitch |
| R-MX-07 | Should | Mismatch state adds standing reach or wingspan (when the card has it) and skill gaps (shooting posterior vs closeout defender, post scoring vs post defense, handler vs on-ball defender); thresholds are registry parameters (R-CX-29) (split from R-MX-01). | `mismatch_state` | cm, probability | Missing card fields: `unknown`, never imputed silently | Fields present for every on-court second where the card has the value | Player cards, CV → engine L2 |

**More measures of this kind (proposals for Aldemir's pick):**

1. Shot-clock use profile per chance: shot clock at initiation, first action, first paint touch and shot; early, middle or late class.
2. Possession path: the ordered string of spots the ball visits (for example top → right wing → right corner → middle); clustering these finds the team's patterns without naming sets first.
3. Touches and passes per chance, distinct players touching, time of each touch (ball movement vs one-player possessions).
4. Handedness: drives to the strong vs weak hand per player, and whether defenders force the weak hand.
5. Screen direction: ball screens angled to the middle vs the sideline or baseline, and the share rejected (handler goes away from the screen).
6. Inbound record: inbounder, side, first receiver, play type for every sideline and baseline throw-in.
7. Bench-side effect: the teams change baskets at half, so the offense attacks in front of its own bench in one half and the opponent's in the other; compare entry sides, set calls and efficiency (coach voice range).
8. Matchup at the start vs at the shot: how many times the shooter's defender changed during the chance, and why.

**The eight proposals as requirements (added 19 Oct, Aldemir: add them).** Phase: rows marked "PBP now" run on play-by-play in the baseline; the others are built after the vision gates pass.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-PS-11 | Shall | Shot-clock use per chance: shot clock at initiation, first action, first paint touch and shot (or end); class early (≥ 20 s left), middle, late (≤ 7 s left), thresholds as registry parameters. Shot clock at the shot runs on the scorebug clock map now (PBP now); the other moments after vision. | `side_flow`, `shots` | s | Shot clock off: `off` | Shot clock at the shot within 0.5 s of hand labels on 95% of pilot shots | Scorebug, CV → shot quality, sets, engine time model |
| R-PS-12 | Shall | Possession path: the ordered list of config/named\_spots.yaml spots (court\_region and spot layers) the ball visits in each chance (with the holder and time at each), stored as a sequence; clustering these finds team patterns before sets are named. | `ball_paths` | spot codes, s | Ball not visible: gap marked, never guessed | Path agrees with hand labels on 85% of spot visits (proposal) | CV → sets, scouting |
| R-PS-13 | Shall | Ball movement per chance: touches, passes, distinct players touching, touch time per holder; one-player possessions flagged. | `ball_paths` | count, s | Deflections without control are not touches | Pass and touch counts within ±1 of hand labels on 90% of chances | CV → playmaking, value |
| R-PS-14 | Should | Handedness: per drive, the hand used and whether it is the player's strong hand; per on-ball defender, whether he forces the weak hand; strong-hand vs weak-hand drive efficiency per player. | `drives` | %, points | Hand unclear at broadcast distance: `unknown`; needs pose quality measured first | Hand agreement ≥ 90% on 100 labelled drives before use | CV (pose), cards → scouting, mismatches |
| R-PS-15 | Shall | Screen direction: each ball screen's angle (to the middle, to the sideline, to the baseline, flat), and use vs reject (handler goes away from the screen); efficiency per direction and coverage. | `screens` | °, % | Slipped or ghost screens tagged separately | Direction agreement ≥ 85% on gold-v1 screens (proposal) | CV → sets, defense |
| R-PS-16 | Shall | Inbound record for every sideline and baseline throw-in: inbounder, side and spot (Rule 7-3.2.b spots), first receiver, play type, time to inbound, result (points, turnover, 5-second violation). Inbound events and spots from play-by-play now (PBP now); receiver and play after vision. | `restarts` | s, m | Throw-ins hidden by a replay: from play-by-play only | Every play-by-play throw-in has one row | PBP, CV → sets (SLOB, BLOB, ATO) |
| R-PS-17 | Should | Bench-side effect: teams change baskets at half, so each half the offense attacks either in front of its own bench or the opponent's; compare entry sides, set types, timeouts and efficiency by bench side, for MSU and opponents. Efficiency split runs on play-by-play now (PBP now) once the bench end is recorded at intake; sides and sets after vision. Registered as a hypothesis candidate before any test. | report | points per 100, % | Neutral courts: bench end still recorded | Bench end recorded for every game at intake; split reported with 95% interval | Intake, PBP, CV → hypotheses, coaching |
| R-PS-18 | Shall | Defender changes per chance: how many times the shooter's defender changed from the chance start to the shot, and why (switch, help, rotation, cross-match, scramble). | `mismatch_events`, `shots` | count | No defender at the shot: `open` | Count within ±1 of hand labels on 90% of shots | CV → shot quality, defense, mismatches |
| R-PS-19 | Should | Hand used on the first dribble after the first frontcourt catch and the on-ball defender's forcing direction; needs pose at broadcast distance (split from R-PS-05). | `first_actions` | m, ° | Catch-and-shoot or catch-and-pass: `none` | Direction agreement ≥ 90% vs hand labels (proposal) | CV (pose) → drives, defense |

## Data platform, capture, products and Analyst Studio

Folded 19 Oct from inboxes 011 and 012 (Mac session), on Aldemir's "add them". Live IDs assigned here; the inbox ID stays in the last column. Rows marked **Priority** are the four Aldemir picked on 19 Oct; the Analyst Studio stands on them. Nothing is built during the freeze.

### Data platform

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-EN-16 | Shall | One command rebuilds any processed game from raw video, raw pulls and config. Stage outputs are content-addressed (R-EN-09) with manifests and current pointers (R-EN-07), so a fix re-runs only the stages whose inputs changed. | rebuild command, stage store | n/a | none | Rebuilding a game twice gives byte-identical outputs; changing one config value re-runs only the dependent stages (pilot games) | new-EN-10 |
| R-EN-17 | Shall | Merged into R-EN-11: Every row ID is derived from content (source, game, type, clock, order, source row ID), never from run order. | ID rule | n/a | none | Two runs on the same inputs give identical IDs; 0 duplicate keys after a re-run | new-EN-11 |
| R-EN-18 | Shall | **Priority.** Every stat leaves the platform through one entry point, metric(metric\_id, grain, keys, filters, parameters, as\_of\_event, variant), run in SQL (DuckDB dialect) over the Parquet lake. A view, a dashboard, a report or a model feature asks by id only and never holds a formula of its own. Where the registry holds several values under one id (wins, losses and share won; points scored and allowed; two forms of one rate), the caller names the one it wants as the variant; the first variant of the binding is the default. | the entry point and its answer rows (R-EN-30) | n/a | A metric without a binding answers status not\_bound; a metric whose registry formula changed after it was bound answers stale\_binding. Neither returns a value. A grain, filter, parameter, variant or cut the binding does not have is refused with an error, never guessed. The layer stays private (R-EN-23): its SQL text and bindings are public, its lake and every answer row are under the private root, and a results file holds aggregates only (rule X-10, resolution C17). | Every metric id of the named list first\_bindings is answered through the entry point for every held game; coverage of the registry is counted by tier and by reason (ALG-QL-6); a second consumer that asks the same id gets the same binding\_hash and the same value; a value a product showed equals the same query asked again; each of the ten common queries (schemas.common\_queries) returns in under query\_time\_budget\_s over two games on the laptop. The last clause is the Shall timing test of the live R-EN-18 (merged in from R-EN-13), kept as a Shall. | 013 (sharpens R-EN-18) |
| R-EN-19 | Shall | **Priority.** Lineage resolves for every output row, inside one snapshot: to its partition (the file hashes to what its manifest says) and to a run record that gave that partition from the partitions the snapshot binds; to the code version and the config hash of that run, each of which opens to the files and the values behind it; to its input rows by the lineage class of its table (ALG-LN-2); and down to a raw row at its address in a raw file whose bytes hash to what its pull row says. It is stored per partition, and per row only as the key columns of its class. | manifests, run records, version documents, key columns, the resolver | count; hops | Frame and second tables are class partition: a row resolves to its whole input partitions, not to single rows (R-DQ-04). A column whose value is carried in from before the row (a score at the start, an ordinal, the side when the opening transition does not set it) resolves to the earlier rows of the game. A count of 0 resolves to the partition it was counted over. A transition the fold infers with no play row behind it resolves to the game row. | For a random lineage\_sample\_share of the rows of every table the stage graph writes (at least lineage\_sample\_min\_rows per table): 100 % resolve, with every file hash on the way computed again from the bytes. The same sample from the snapshots before a correction: 100 % resolve and none reaches the pull of the correction. | 013 (sharpens R-EN-19) |
| R-EN-20 | Shall | Continuous integration on every push: tests, data contracts, invariants, metric unit tests on the pilot fixtures, and a secret and licensed-data scanner (the repo is public). | CI | n/a | none | A push with an API-key pattern or a licensed file is blocked; CI runs on every commit to main | new-EN-14 |
| R-EN-21 | Shall | Reproducible environment: pinned Python version and a committed lockfile; tests run from a clean checkout. | lockfile | n/a | none | A fresh clone passes all tests with one install command | new-EN-15 |
| R-EN-23 | Shall | The query layer stays private: no row-level result leaves the private store; exports are aggregates through the published-number gate. | rule | n/a | None | A query from the public repo path fails; export paths write aggregates only. | EN-18 → RG-11, DQ-15 |
| R-EN-24 | Shall | Harnesses built under the build freeze (tools/state/, tests/state/) are deleted before any production code is built (Aldemir 19 Oct). | rule | n/a | None | Neither folder exists at the first production commit. | Freeze → P0 |
| R-EN-25 | Shall | The first build is the 43 + 4 tables of D04 (including clock\_map, state\_transitions, state\_segments, video\_segments, pbp\_versions, stat\_corrections, stage\_outputs); other specs stay proposed until a requirement needs them (D04, 19 Oct). | tables | n/a | None | The first build's table list equals the D04 list. | Schema → P0 |
| R-EN-26 | Should | Game-day run book for live operation: start and stop steps, fallbacks when a sensor or feed fails, and who is alerted for each alert and how fast. | document | n/a | None | Run book tested on one live game before any live output. | Live operation → PR-15, VA-14 |
| R-EN-27 | Shall | The lake is plain Parquet files in the layout of cross\_item.layout: one partition per (table, stage, output key, game, pass), a manifest per partition and an append-only current pointer. The files are the stored truth; the SQL engine only reads them. No database file is a source of truth. | the lake folders, manifests and pointers | files; bytes | none | A manifest on 100 % of partitions; a pointer for every (table, game, pass); building the lake twice into two empty folders gives equal file hashes for every partition. | 013 (splits R-EN-18) |
| R-EN-28 | Shall | One view per grain of the fixed list (frame, second, event, possession, chance, lineup\_stint, player\_game, team\_game, game, player\_season, team\_season). The view text is SQL in the repo, with a header that names its grain, key, filter columns, clock or tip column and gate column. Every binding reads exactly one grain view, so a row of the player view carries the totals of the player's team and of the other team that a player rate divides by. Season grains are aggregations of the game grains. A grain view keeps every stored row; the numbers the fold counted for a game that failed the game gate are not served (DD-QL-8), by the entry point or by a focus table macro. | views v\_event, v\_possession, v\_chance, v\_lineup\_stint, v\_player\_game, v\_team\_game, v\_game, v\_player\_season, v\_team\_season; v\_second and v\_frame defined, not served; table macros focus\_game and focus\_possession | n/a | v\_second and v\_frame are defined (columns in schema/platform\_changes.yaml) and answer no\_data until state\_second and state\_frame exist. Four columns of v\_event, two of v\_possession, two of v\_chance and five of v\_lineup\_stint that the change set lists are not served yet (schemas.not\_served\_yet). | Each served view returns one row per key of its grain (0 duplicate keys, 0 null keys) on every held game; row counts equal the stored tables; the focus table macros equal the focus views of item 1 cell for cell and give 0 rows of a game that failed the gate. | 013 (splits R-EN-18) |
| R-EN-29 | Shall | A metric is served only through a binding: its id, the grain view (or the two views, team row and player row, when the same text holds on both) it reads, named component aggregations (sum, max, min, count or row count over one SQL expression each; a condition is written as CASE inside the expression), a value expression over components, parameters and other metric ids, the component that is n, unit, parameters with the registry defaults, the minimum n and the interval method. A binding may hold named variants: value expressions under one id. The binding stores the sha256 of the registry's formula text it was written against. A rate is numerator over denominator of summed components, so it re-aggregates from game to season without a second formula. A row enters a value only when every component the value or n names is there on it: a row that lacks one enters no component, and the answer counts it (n\_rows\_left\_out). So a season rate reads its numerator and its denominator from the same games, and equals the ratio of the summed components of its own game answers. The compiled SQL text depends on the metric, the grain and the variant only: every key, filter and cut is in the text as an optional predicate, so two calls with different filters run the same text. | the binding file and the compiled SQL text with its binding\_hash | n/a | A metric that is not a sum-then-divide (a median, a rank, a rating fitted over a season) is bound with kind: custom and a full SQL text; it must say regrain: none. No custom binding is written yet. A largest or smallest value re-aggregates as the largest of the largest (regrain: extreme). | Every binding compiles; its formula hash equals the registry's; for every ratio binding the components of a season row equal the summed components of its game rows; no game answer holds some of its components and not others; the count of season rows that leave a game row out, and of season rows where the mean of the game values would give another number, is reported. | 013 (new) |
| R-EN-30 | Shall | Every answer row carries metric\_id, variant, grain, the grain keys, value, n, the unit of n, the interval (lo, hi, method, level), the minimum n and min\_n\_met, status, unit, the component values, the rows read and the rows left out because a component was missing on them (n\_rows, n\_rows\_left\_out), the box the rows were read from (official, pbp\_fold or mixed), binding\_hash, registry\_version, snapshot\_id and lineage\_handle. A value that cannot be computed is null with status undefined (zero denominator), no\_data (no input row, or no row on which every component is there) or not\_bound; it is never 0. A value below its minimum n is returned with status below\_min\_n, for description only. | answer rows | per metric | Counting stats have no interval (method none). A single game has no interval for a per-possession rate (the registry calls it descriptive). | On the held games: 0 answers with a null field among metric\_id, grain, status, binding\_hash, snapshot\_id, lineage\_handle; every zero-denominator case answers undefined; a player without a row answers no\_data. | 013 (new) |
| R-EN-31 | Shall | A session is opened with as\_of\_known (a UTC time, or latest), optional pins (a state\_version per game) and the box mode (official\_then\_fold, or fold\_only for any game from play-by-play alone). Opening binds one output per (table, game, pass) and gives the snapshot\_id (ALG-QL-1). as\_of\_event is an argument of the metric call: a cut inside a game (period, seconds remaining) on a binding whose view has a clock, or a cut over games (tip time before a cut-off) on a binding whose view has a tip time. A needed output that is not built is an error, never a silent fall back to another version. A bound file that does not hash to what its manifest says is an error too (E-MANIFEST): a snapshot id names content, so one id never stands for two values. | the session binding; snapshot\_id | UTC time; (period, s) | A cut inside a game on a binding that reads whole-game box rows is refused (E-AS-OF): the official box has no clock. | A session opened as of a time before a correction returns the values served before it; opened as latest, the values of a clean lake built from the corrected file alone; the two carry different snapshot ids. A pin to the old state version binds the outputs of the as-of session and carries its snapshot id (the id names content, not the way it was asked). A pin to a version that is not built raises the error. A partition file changed by hand with its row count kept raises E-MANIFEST. A halftime cut equals the first-half points of the score track. | 013 (new) |
| R-EN-32 | Should | Beyond the Shall timing test of R-EN-18 (ten common queries over two games): a metric call over one season of one team returns within query\_time\_budget\_s on the laptop, and opening a session over all held games within the same budget. | timings in the prototype result | s | Frame and second grains are out of scope until they are served. | Median and largest time of the calls of first\_bindings over the held games. | 013 (splits R-EN-18) |
| R-EN-33 | Shall | Stages are declared as one graph: per stage its id, the tables it reads, the tables it writes, its lineage class, the config keys and the code files it reads. The graph has no cycle and every table has one writer. The declaration is the one the code runs with. Every repo file a stage can reach is declared, and every config key it reads is declared. | the stage graph (lineage.stage\_graph here; config/pipeline.yaml after the freeze); the two declaration checks | n/a | A served value is a query, not a stage run: metric\_serving is in the graph for its reads; its record is the log of served values. | Cycle and one-writer checks pass. The graph of the pack equals the stage table of the code. A walk of the names a stage's functions use reaches no repo file the stage does not declare. A recorder on the config finds no key read that is not declared. Changing a config key or a code file re-runs exactly the stages that declare it and the stages below whose input slices changed, and the current outputs then equal a build from nothing under the same change. | 013 (splits R-EN-19) |
| R-EN-34 | Should | The cost of lineage is measured: bytes of key columns, manifests and run records per output row, per table, and as a share of the partition bytes. | the overhead table | bytes per row; share | none | Overhead reported per table and per key column; total at most lineage\_overhead\_cap\_share of the partition bytes of the current snapshot. | 013 (new) |
| R-EN-35 | Shall | The current pointers of one game move together. A pipeline run for a game appends its pointer lines when its last stage has succeeded. A run that fails appends none: the snapshot served before is the one still served, and no snapshot mixes the outputs of two versions. | the pointer log; the runner | count | none | A correction whose fold is made to raise: 0 pointer lines added, the bound outputs before and after are equal, the raw pull is kept. A snapshot built by hand from the events of one version and the fold of another does not resolve. | 013 (new) |
| R-DQ-18 | Shall | Data observability per table and game: row volume, null rates, freshness and value distributions, with alerts; drift verdicts from game 11 (K17). | monitors | count, % | none | Every table has monitors; an injected fault (dropped rows, shifted clock) raises an alert within one run | new-DQ-11 |
| R-DQ-19 | Shall | A game enters products only when the game gate passes (ALG-TN-4): a game record exists, both sides are present in the rows, every period is covered by rows and no stretch of the game clock longer than gate\_max\_clock\_gap\_s is without one, the final score equals the game record, in every period the points on the scoring rows of each side equal the rise of that side's score, the machine gate holds, and the counted breaks of every class are under their cap (pbp\_status ok or ok\_with\_gaps). The gate writes one game\_gate\_results row; v\_game serves pbp\_status and lineup\_status from it, and the stored games row is not written by the gate (rule X-15). A failed game is listed with its numbers, kept, and left out of every aggregate and every focus view. | game\_gate\_results per game and state\_version; v\_game.pbp\_status, v\_game.lineup\_status | count; share | Lineup-grain metrics also need lineup\_status = ok; every other grain needs only pbp\_status in (ok, ok\_with\_gaps). A game record that is not final (a schedule pull) fails the score check and is reported as broken\_score, never repaired. A game no games file names is missing\_record: listed, not folded, never a crash. Two equal baskets exchanged between the sides inside one period keep every sum of the gate; only the official box shows that (ACC-DP-QL-14). | Every held game has a status. The game whose rows carry one team only (P03) is broken\_attribution. Every break of every game has a class (rule X-8); every spec\_fault kind names a written proposal. Made-up games that must fail do fail, each with its status: a period removed, the middle of a half removed, the end of the game removed (broken\_coverage); made baskets moved to the other side with the running score untouched (broken\_attribution); a record that is not final (broken\_score); no record (missing\_record). | 013 (new) |
| R-DQ-20 | Shall | A served value equals its reference. For every bound metric: a second computation that shares no code with the binding, the compiler or the views. For a metric the publisher shows: the published value within half a unit of its last digit. For a metric the L4 reproduction checked: the stored reproduction values. A value served from the fold alone is compared with the official box where both exist. | the comparison tables of the prototype | per metric | A mismatch with a known cause (the source defines the stat differently; the box and the play-by-play disagree) is listed with the cause and the count; it is not hidden and not counted as a match. Where the cause is a definition, the call that reproduces the publisher's number (a parameter or a variant) is named and must match. | For every binding, grain and variant: matches, mismatches and causes. Counting stats from the official box: 100 % equal. Ratios: within value\_abs\_tolerance of the second computation. | 013 (splits R-EN-18) |
| R-DQ-21 | Shall | A changed input is found. Verifying the lake computes again the hash of every file a pull row or a manifest names; a mismatch names the file. The partitions that rest on the file are flagged by rule: a partition is flagged when every run that gave it read a flagged input (ALG-LN-4). A partition that a run of another version also gave, from inputs that are not flagged, is not flagged. | the verify command and its report | count | A partition is never opened when its file does not hash to what its manifest says; a row above it fails with the name of that partition. | Change one bit of one stored raw file, of one received body, of one partition file: exactly one hash mismatch, the changed file. For a raw file the flagged set equals what the snapshots of that pull bind and no snapshot of another pull of the game binds, plus the diff and the change sets of the correction. Nothing of another game is flagged. | 013 (new) |
| R-DQ-22 | Shall | Every served metric value that differs between the snapshot before and after a correction is written to stat\_corrections with old and new value. Served means what the entry point of item 2 answers: every bound id and variant, the official box first, the game gate applied; a value that is withdrawn because the corrected game fails the gate is a correction too. Whether a product had shown the old value is not stored in the row: view v\_stat\_correction joins the log of served values at read time, so a value shown after the row was written is still found. One table for both causes of a correction: an official box stat is served as a metric value, so a re-credited box stat is a row here with its old and new value (the live R-SY-20 lands box re-credits in the table of this name). | stat\_corrections; view v\_stat\_correction | per metric | A box stat that no registry id serves has no row here; it stays in the diff of the two box versions, which this pack does not design (OQ-DP-PV-8). Season-grain values move with their games and are not written as rows in 0.1.1; a season answer that binds a changed partition carries a new snapshot id. | For one synthetic correction on every held game: the stat\_corrections rows equal the set of answers of the game grains (team\_game, player\_game, game) that differ between the session before and the session after, withdrawn values included; a served value that did not move has no row; 0 rows for a cosmetic change. For every synthetic correction: the rows the stage writes equal the values that differ between the lake before and a clean build of the corrected file. | 013 (splits R-SY-20) |
| R-FD-19 | Shall | Merged into R-DS-05: ID crosswalk over time for teams, players, coaches and officials across ESPN, CBBD, KenPom, Torvik and EvanMiya, with valid-from, valid-to and known-at dates. | `id_crosswalk` | dates | none | 100% of pilot-roster players resolve in every source used; transfers and name changes resolve to one player\_id | new-FD-13 |
| R-FD-20 | Shall | games records which team is listed home, where the listing comes from (games.home\_away\_source) and whether the site is neutral. At a neutral site "home" is the home-listed team of the source of record. No metric reads a side as a venue effect: venue effects read site in (home, away, neutral), which the team-keyed view derives. | games.home\_away\_source; site in v\_team\_game and v\_player\_game | n/a | When two sources list the sides differently the source of record wins and the disagreement is a logged discrepancy, not a second row. | Every held neutral-site game gives site = neutral on both team rows; every other game gives one home and one away row. | 013 (new) |
| R-SY-20 | Shall | **Priority.** Play-by-play is pulled again after a game on a fixed schedule. Every pull is stored; every distinct content is a version; two versions are diffed play by play. After a change the game is re-folded whole, the rows that differ from the old output are written as a change set, and only stages and metric values whose declared inputs changed are re-run. No row that ends before the earliest changed instant differs. A corrected version passes the game gate again before anything of it is served. Kept from the live row, word for word in meaning and not designed further by this pack: the official box score is pulled again every box\_repull\_interval\_days for processed games; every box pull is stored as a version with a content hash; a box stat that changes is logged with its old and its new value; outputs that depend on a changed version are re-run within rerun\_within\_days. | pbp\_versions, pbp\_version\_pulls, pbp\_diffs, change\_sets, stat\_corrections | s; count; days | A change in cosmetic fields only (pbp\_versions.params field\_classes) makes a new version and re-runs nothing below the parse. Three departures from the letter of the live row, each stated: the clock-overlap rule is replaced by the change set and declared inputs (OQ-DP-PV-3); the official-box clauses and the 7-day bound are carried over but have no design, no prototype and no test here (ACC-DP-PV-10, OQ-DP-PV-8); stat\_corrections holds served metric values that moved, not raw box cells (R-DQ-22 says why). | Synthetic corrections of eight kinds on every held game (ALG-PV-6): the incremental result equals a clean full build, 0 changed rows end before the earliest changed instant, the old version is unchanged and readable, the changed rows resolve to the new pull, and the gate status of every corrected version is reported. For the official box and the re-run bound: 100 % of box diffs logged and every dependent output re-run within rerun\_within\_days (the live test; not yet testable). | 013 (sharpens R-SY-20) |
| R-SY-21 | Should | At a live game, measure how late the play-by-play feed and the B1G+ stream run against real time (measurement only; allowed by Aldemir 11 Nov). | delay distribution | s | None | Delay distribution per source (median, p95) recorded with the game and time. | Live capture → SR-21, PR-15 |
| R-SY-22 | Shall | An on-floor player is given a side through team ids, never through a team name and never by default (ALG-TN-2). A label that maps to neither side is break LIN-01 and the player is left out of both lineups. | lineup\_home and lineup\_away segments; break counter LIN-01 | count | none | On the held games: LIN-01 counted per game; 0 players placed on a side by default; after the rule the mirror test of R-MD-37 holds on every gate-passing game. | 013 (new) |
| R-SY-23 | Shall | Two versions of a game are diffed on the source's own play id: plays added, removed, changed (field by field with old and new value), moved inside their second, and re-keyed. Every changed field has a class (cosmetic, timing, attribution, structural) and the diff names the earliest changed instant. | pbp\_diffs; the summary columns of pbp\_version\_pulls | count | A source play id that appears twice in one pull is break ID-01; the rows are matched by id and occurrence. | For every synthetic correction the diff reports exactly the edit that was made (kind, play, fields) and nothing else; the source play id is unique in every held pull, or the duplicates are counted. | 013 (new) |
| R-SY-24 | Should | A finished game is pulled again repull\_offsets\_days after its end and then once in the season sweep. A pull is skipped when the source answers "not modified" to the stored ETag. | the pull schedule; schedule\_slot on every pull | days | A game whose pbp\_status is not ok is pulled again at every slot until it is. | Every processed game has a pull in each due slot; a slot missed by more than a day is listed. | 013 (new) |
| R-SY-25 | Shall | A correction between versions never edits a stored row. The new state is the fold of the corrected version (a new state\_version); the change set against the old output lists every row inserted, retracted, changed or renumbered, by row identity and content. A correction that happened inside the game is one version's own T18 transition, not a new version. | a new state\_version; change\_sets per table | count | none | For every synthetic correction: applying the change set to the old output gives the new output (0 rows differ), and the new output equals a clean full build. | 013 (splits R-SY-15) |
| R-SY-26 | Shall | Consumers never lose the past. The old version stays on disk and readable; a session opened as of a time before the correction returns exactly what it returned before the correction was ingested; the current pointer moves forward only by appending. | current\_pointers; the as-of session | n/a | none | File hashes of every old partition are equal before and after the correction; metric values of an as-of session before the correction are equal before and after. | 013 (new) |
| R-SY-27 | Shall | The clause of R-SY-20 that the live text merged in from R-SY-12 (every pull stored as a version with a content hash), made exact. Every pull of play-by-play is stored before parsing with its body, the sha256 of the body, every response header and the fetch time. The version id is the hash of the canonical play rows in file order; a pull whose content equals the current version makes no new version and re-runs nothing. | raw\_pulls, pbp\_version\_pulls, pbp\_versions | n/a | A "not modified" answer to a conditional request stores the pull without a body and keeps the version. | Registering the same file twice gives two pulls, one version and 0 new partitions. Every held pull has its headers stored, or is counted as a pull without headers. | 013 (splits R-SY-20) |
| R-DT-23 | Should | Uncertainty is carried into every tracking-based stat as an interval (position error, identity confidence, imputed share), not dropped after tracking. | intervals | per stat | none | Each tracking stat has a 95% interval; interval coverage on gold-v1 within 90–98% | new-DT-15 |
| R-DT-24 | Shall | Every crossing of two players (centre distance < 1.0 m with a bearing flip >= 90 degrees) carries an id-swap risk flag that the identity layer reads (Aldemir 23 Oct). | flag | n/a | None | Flag on 100% of crossings found on gold frames; R-ID-06 re-confirmation runs on every flagged crossing. | Movement grammar (bigs.yaml) → ID-06 |
| R-MD-35 | Shall | **Priority.** Every stored table names a side as home or away (wide state columns, side enums) or by team\_id (long tables). No stored column, enum value, default or constant refers to one programme or to "us". games.home\_team\_id and games.away\_team\_id are the only place a side meets a team. | every stored table of schema/tables and of schema/platform\_changes.yaml | n/a | A column relative to the row's own team (opponent\_\*, own\_\*) may stay when the row carries team\_id and its definition says "relative to the row's team". Raw scorebug readings are left / right until joined to the bug template of the game. | The audit ALG-TN-1 flags 0 columns without a disposition, and nothing this pack adds is flagged. This replaces the live test of R-MD-35; each clause of the live test is carried by another row. The fold on a game the focus programme does not play, with 0 untyped transitions and 0 segment breaks: R-MD-36 (ACC-DP-TN-2, ACC-DP-TN-9). 0 nulls in team-relative state: R-MD-36, as 0 rows of a side-credited play type without a side (ACC-DP-TN-2). The derived relative fields equal to the neutral ones on 100 % of rows: R-MD-38 (ACC-DP-TN-6). | 013 (sharpens R-MD-35) |
| R-MD-36 | Shall | The pbp\_only fold takes one game record and one play-by-play version and nothing else: no team name, no team-id constant, no focus team. It types every row (0 untyped transitions), leaves no segment break, rebuilds the walk's state from its segments, and gives the same ids on a second run and with both team names replaced by codes. Every row of a play type that is credited to a team carries a side: none is left to official stoppages, period and game ends and the opening jump-ball row. | state\_transitions and state\_segments per game and state\_version | count | A game that fails the game gate (R-DQ-19) is still folded and reported; it is kept out of every product. | On every held game: TRN-01 = 0, SEG-01..04 = 0, 0 cells differ between the view from segments and the walk, 0 rows of a side-credited play type without a side (the clause "0 nulls in team-relative state" of the live R-MD-35), the same transitions and segments on a second run and with names replaced by codes. On a game in which the focus programme does not play: the same. | 013 (splits R-MD-35) |
| R-MD-37 | Shall | The stored state has no preferred side. Folding a game with home and away swapped in the input gives the mirror image of every stored row (ALG-TN-3). A transition keeps its id. A segment id holds the dimension name, so it is computed again after the swap. | the mirror test, per game | count | none. A game whose labels are broken fails the gate first and is reported as such, not excused. | fold(mirror(x)) = mirror(fold(x)) on every held game that passes the game gate: 0 transitions and 0 segments differ, and the break counters of the two folds are equal. | 013 (new) |
| R-MD-38 | Shall | Team-relative values exist only in views. A team-keyed view has one row per (game, team\_id) with the other team's values in opp\_ columns. A focus view takes focus\_team\_id as a required parameter with no default and shows \*\_focus and \*\_other columns, margin\_focus, ball\_focus and site\_focus. MSU is one value of that parameter, supplied by the product that asks. A focus view of the fold (focus\_possession, focus\_second) is a product: it gives no row of a game that failed the game gate. | views v\_team\_game, focus\_game, focus\_second, focus\_possession | n/a | A game the focus team does not play gives no rows, not nulls. focus\_game shows the game row and the final score of the game record, which the gate does not judge, so it keeps its row for a game that failed the gate when the team has an official box. | For both teams of every held game: score\_focus + score\_other = home\_score + away\_score on every row; the focus view of team A equals the focus view of team B with focus and other swapped; the focus view of one team is cell-identical on the game and on its mirror, except side\_focus and site\_focus, which follow the listing (home and away exchanged, neutral stays); a call without focus\_team\_id is refused; the SQL of the query layer holds 0 team-id literals. | 013 (splits R-MD-35) |
| R-CS-13 | Should | Measured cost and throughput model per game: GPU-seconds, storage, API calls and money per stage. | cost model | s, GB, calls, $ | none | Season plan from measured per-game numbers; actuals within 25% of plan after 5 games | new-CS-11 |
| R-HR-14 | Shall | A chosen labelling tool for gold-v1, with inter-rater agreement measured on a shared sample (Aldemir and Claude); the tool and its licence are logged in the licence register (from R-HR-11). | tool, agreement report | kappa | none | Tool documented; agreement per label type on at least 100 shared items (the owner against himself on blind re-shows, and against the session's blind labels; 0.80 for labels a gate reads, 0.75 elsewhere) | new-HR-10 |

### Capture (2026-27 recordings; YouTube replays are 29.97 fps)

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-VI-23 | Shall | Own recordings capture the broadcast at its native rate (720p59.94 or 1080i59.94), deinterlaced to 59.94 fps progressive, the full game including stoppages, with original audio. | video files | fps | Source only available at a lower rate: recorded and flagged | 59.94 fps constant, no dropped frames over a full game; timing tests then use ±2 frames (16.7 ms each) | new-VI-17 |
| R-VI-24 | Should | Record from the live start to the final without cuts, so the clock map is continuous. | video files | s | Recording failure: gap logged | Video time linear to UTC for the whole recording | new-VI-18 |
| R-VI-25 | Should | Capture UTC timestamps at recording time, so in-game market prices join by real time, not by play-by-play wallclock (which runs backwards up to 227 s). | timestamps | s | none | est\_utc error ≤ 1 s for every transition of a recorded game | new-VI-19 |
| R-VI-26 | Shall | Quality ladder. Every layer (L0 to L8) is proved first on the best public-broadcast footage (1080p or better, true 59.94 frames a second where it exists). The same games are then copied down to 720p and 30 frames a second, with the bitrate of the usual recordings, so every play exists twice. The loss per layer is measured with the high-quality result as the reference (for example what 30 fps costs tracking through contact, what 720p costs jersey reads and pose). The gap is then closed by training and tuning on the degraded copies with the high-quality outputs as targets. The reference is a model output, not truth: the final number of a layer always comes from the truth sources of the scoreboard (R-VA-20). A 1080p upload is used as the high rung only after it is measured to hold native detail; an enlarged 720p picture is not 1080p. (Aldemir, 4 Dec 2026) | scoreboard number per layer at each rung; loss table | layer metric; points | A layer with no footage at the high rung is reported at 720p and 30 fps only, and says so (R-GT-03). | For 100% of layers with a passing number, the run record holds the number at both rungs on the same games, with the loss; every high-rung claim cites a native-resolution check of its source; the degraded copies come from one scripted recipe whose settings are logged. | Aldemir 4 Dec 2026 |

### What the data serves

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-PR-14 | Shall | Views catalogue: each output (post-game report, opponent scouting packet, player card, lineup board, in-game state panel, pre-game card) lists its audience, grain, metrics by registry ID, refresh time and as-of rule. | catalogue | n/a | none | Every view's numbers resolve to metric IDs; 0 numbers defined only in a view | new-PR-12 |
| R-OS-07 | Should | League-wide opponent packets from play-by-play alone (state fold, possessions, chances, box and PBP tiers of the stat catalogue) for every Big Ten opponent before each game. | packets | n/a | none | Packet ready 24 h before tip for every 2026-27 Big Ten opponent | new-OS-05 |
| R-PR-15 | Should | The live game state shown as one panel per game, readable at any instant of a recorded game. | panel | n/a | none | Panel at any instant equals the as-of view of the stored truth (0 differences on the pilot games) | new-PR-13 |
| R-PR-16 | Shall | Every model has a model card (data, period, features by metric ID, held-out and walk-forward scores, known failures); every prediction stores the model version. | model cards | n/a | none | 100% of stored predictions resolve to a model card | new-PR-14 |
| R-PR-17 | Shall | The views catalogue is one file with a schema (view id, audience, grain, metrics by registry id, refresh, as-of rule, latency tier, privacy class), checked in CI. | catalogue | n/a | None | Every view of the R-VZ and R-AS rows has an entry; CI fails on an entry missing a field. | Views → VZ, AS |
| R-PR-18 | Should | The private review tools used for labelling are catalogued views with their label types and users. | catalogue | n/a | None | Each review tool in use has an entry. | Review tools → HR |
| R-PR-19 | Shall | Every view states who may see it (owner only, staff, public) and what it may export; no view exports video or face crops outside the private store. | access class | n/a | Staff views listed but excluded until staff respond | Catalogue entries carry an access class; export audit finds 0 video frames outside the private store. | Views → RG-02 |

### Analyst Studio (new family R-AS)

Aldemir's words: "a live dynamic editing scale ... like a studio vibe ... click on everything you can, such as the computer vision, the models, the players, the score ... an interface for data scientists to work out the most efficient way." A canvas where every object on screen can be selected, inspected and changed, and every change shows its effect.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-AS-01 | Shall | One game canvas: video, top-down court, game-state panel and timeline, synchronised through the clock map; scrubbing any one moves the others. | canvas | s | none | At 100 random instants of a pilot game, video frame, court positions and state panel refer to the same game-clock instant (100%) | new-ST-S01 |
| R-AS-02 | Shall | Everything is selectable (detection box, track, player, ball, score, clock, state segment, transition, event, set, coverage, stat value, model output); selecting shows value, source, confidence, model or rule version and lineage (R-EN-19); a stat also shows its formula and metric ID. | inspector | n/a | none | 100% of on-screen objects open an inspector; lineage resolves for every selected value | new-ST-S02 |
| R-AS-03 | Shall | Edits are proposals, never overwrites: relabel an identity, set, coverage or event; move a boundary; change a parameter (R-CX-29); swap a model version. Each edit makes a draft state version with a diff; only Aldemir promotes a draft. | draft versions | n/a | none | The current state version stays byte-identical until promotion; the diff lists exactly the changed rows | new-ST-S03 |
| R-AS-04 | Shall | Live recompute: after an edit only the affected segments, stats and predictions are recomputed (changed clock range, K09) and the screen updates. | recompute | s | none | Possession-scope edit visible in ≤ 2 s; whole-game parameter change in ≤ 60 s on the pilot games (proposal) | new-ST-S04 |
| R-AS-05 | Shall | Model bench: pick the version of each stage (detection, tracking, team, jersey, pose, court, OCR, action, value, sequence model) and compare versions side by side on gold-v1 with metrics and failure cases. | bench | per metric | none | Two versions compared on gold-v1 with per-slice metrics in one view; the chosen version recorded in the run record | new-ST-S05 |
| R-AS-06 | Shall | Selections become queries: lasso players or a court zone, brush a time range, or filter by state ("clutch, MSU ball, after timeout"); the Studio writes the SQL over the query layer with metric IDs; saved selections are named shortcuts. | SQL export | n/a | none | Every selection exports its SQL; re-running it returns the same rows | new-ST-S06 |
| R-AS-07 | Should | Shortcuts and a command palette for every action (next possession, next disputed label, jump to clock, toggle layers, run a saved selection). | palette | n/a | none | Every action has a command; the 20 most used have keys | new-ST-S07 |
| R-AS-08 | Should | Parameter sensitivity: for any parameter, show how dependent stats and win probability move across its range before committing. | sweep view | per metric | none | A sweep renders for every metric that declares the parameter | new-ST-S08 |
| R-AS-09 | Shall | Audit and safety: every edit records who, when, why and the versions before and after; edits are reversible; edits on held-out games are flagged so they cannot leak into training (D19). | audit log | n/a | none | 100% of edits logged; undo restores the previous version byte-identically; held-out edits flagged 100% | new-ST-S09 |
| R-AS-10 | Shall | Private by design: runs on the private store, video never leaves it, no face crops exported, the JEV lane is read-only and separate. | access rules | n/a | none | No export path writes video or face crops; the Studio never writes to the JEV log | new-ST-S10 |
| R-AS-11 | Should | Network view: for the selected frame or possession, each neural network's architecture, input, output and, where available, attention or saliency. | explain view | n/a | Models without an explanation method: input and output only | For the detector, jersey reader and sequence model: input, output and one explanation map for a selected instant | new-ST-S11 |
| R-AS-12 | Should | Layers: toggle overlays (boxes, tracks, IDs, court lines, passing lanes, spacing hull, defender matchups, transition numbers, value heat map) on video and court. | overlays | frames | none | Each overlay toggles independently and stays aligned within 1 frame | new-ST-S12 |
| R-AS-13 | Shall | A served metric value explains itself. From its lineage\_handle the platform returns the binding text, the snapshot, the grain rows that were aggregated, the stored rows behind each component, the events and transitions behind those and the raw rows behind those, with the code version and the config hash of every table read (ALG-LN-5). A snapshot id opens to the outputs it stands for. | the "why is this number" trace; the snapshot log | n/a | Play text is licensed: a public trace shows counts, or the made-up text of a made-up game. A value served from the official box ends at its row of the box file, not at play rows. The rows a value is conditioned on (the game row, the gate row) are shown apart from the rows that give its number. | For three values of one held game served from the fold alone (a team count, a team ratio, a player count): the trace reaches raw play rows, and per component the rows reached are the rows a count written against the raw file gives. One value served from the official box ends at the number in the box file. | 013 (splits R-AS-02) |

## Measurement methods (picked by Aldemir, 20 Oct)

New family R-MM: methods that make our measures better or cheaper. Picked from Claude's list of 14 on 20 Oct (items 1, 7, 8, 9, 11), plus a free-throw routine measure that replaces the face-based idea (see the note under the table).

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-MM-01 | Shall | Smooth shooting surfaces: each player's make probability is estimated as a continuous surface over the half court (spatial hierarchical model with a D-I population surface as the prior, e.g. a Gaussian-process or basis-function model), then integrated over each named spot and sector x ring cell for R-PC-23. The raw spot counts stay stored beside it. Runs on play-by-play coordinates now. | `player_shot_surface` | probability 0-1 | Shots without coordinates excluded from the surface, counted by shot type | On the 2025-26 season held out by game: log-loss of the surface ≤ the fixed-spot posterior (R-PC-06a) at every attempt band (< 30, 30–100, > 100 shots); 80% intervals cover 75–85% | PBP coordinates → R-PC-23, R-PC-24, shot quality, engine L2 |
| R-MM-02 | Should | Commentary as weak labels: speech-to-text of the broadcast commentary with word-level timestamps; named players and event words ("drives", "kicks", "switch", "and-one") become weak labels for identity and events, never ground truth. Transcripts stay private with the video. | `commentary_tokens` | s | Crowd noise or no commentary: no labels | On the pilot games: share of commentary player mentions that match the tracked ball handler within 2 s, reported; jersey-identity accuracy with vs without these labels on gold-v1 | Audio → identity, events, R-MM-05 |
| R-MM-03 | Shall | Merged into R-RF-01: Whistle detection from audio: onset time of every referee whistle, matched to the foul, violation or stoppage it starts; used to time events and to anchor the clock map. | `whistles` | s (±0.05) | Whistle masked by crowd or music: `not_heard`, event timed from video | Recall ≥ 90% of play-by-play fouls and violations on the pilot games; onset within 0.1 s of hand labels on 90% (proposal) | Audio → events, clock map, officials |
| R-MM-04 | Should | Shot arc fitting: fit a ballistic trajectory to the ball's tracked positions in flight; report release height and angle, apex height, entry angle at the rim plane (M-SHOOT-068) and the sub-frame time the ball passes the rim. Feeds made-basket timing (R-MB-04). | `shot_arcs` | m, °, s | Fewer than 5 visible flight frames: no fit, flag `arc_unfit` | Fit residual reported per shot; entry angle within ±3° of a hand-measured sample of 50 shots (proposal); share of shots fitted per game | CV → shooting mechanics, R-MB, shot quality |
| R-MM-05 | Shall | Active learning for labelling: the hand-labelling queue for gold-v1 and later games is ranked by disagreement (between models, between sources, and invariant breaks), so labelling hours go where they change the model most. | labelling queue | count, h | Random audit share (initially 10%) kept so the queue does not bias the test set | Same labelling hours give a better gate metric than random sampling on at least two vision gates (compared once) | CV, PBP, scorebug → R-HR-14, gold-v1 |
| R-MM-06 | Should | Free-throw routine and pressure, without faces: per attempt, time from receiving the ball to release, dribble count, routine length vs the player's own median, release-mechanics consistency from body pose (elbow, knee, release height), plus game context (leverage, score margin, attempt k of n, previous free throw, crowd audio level). Make or miss is modelled on these against the player's own free-throw posterior. Arc consistency is added once 3-D ball height passes R-CG-11 (from R-PL-08). | `free_throws` (columns) | s, count, ° | Close-up camera hides the routine: timing from the wide shot only | Routine timing within 0.2 s of hand labels on 90% of pilot attempts; model reported with intervals, registered as a hypothesis before any claim | CV (pose), audio, PBP → player cards, hypotheses |

**Face-based free-throw emotion (Aldemir's question, 20 Oct): not adopted, pending his decision.** Reading emotion from faces at the line is technically possible on close-ups, but (1) it conflicts with the project rule "no face data"; (2) facial expressions are a weak guide to inner state, so the signal would be noisy and hard to defend; (3) face analysis of student-athletes is biometric data with legal and ethical risk, and would hurt the MSU pitch. R-MM-06 measures the same idea (nerves and routine under pressure) from timing, body mechanics and context instead. If Aldemir wants faces anyway, it needs his explicit override of the face rule.

**Open, from Aldemir 20 Oct:** "trapezoid of excellence" — not in the doc, the taxonomy or the stat catalogue, and no public definition found. Waiting for his definition (who uses the term, which court area) to add it as a named zone with its own stats.

## Context features

Everything outside the play itself, listed without weights; each one will be tested, not assumed.

**Venue and crowd**

- Home, away or neutral; the specific arena; attendance and share of capacity; student section size; altitude
- Home-court history per team: how much each opponent gains at home
- Arena details: floor color, lighting, the backdrop behind each basket (shooting background), rim type

**Travel and schedule**

- Flight time and distance, time zones crossed, bus vs flight (your one-to-five-hour flight point)
- Days of rest for both teams, games in the last 7 and 14 days, back-to-back road games, first game home after a road trip
- Exam weeks, holidays, game time (noon vs night), day of week

**Officials**

- Referee crew identity, each referee's foul-rate tendency, home-foul tendency

**Jerseys (your idea)**

- MSU green vs opponent white, MSU green vs opponent colored, MSU white vs opponent colored, every combination
- Watch for confounding: in college the home team usually wears the light jersey, so jersey color mostly tracks home or away. The test has to separate the two, or it will rediscover home-court advantage and call it jersey color.

**Weather**

- Game-day and travel-day weather at both cities, mainly as a travel-disruption signal

**Stakes and storylines**

- Conference standing, seeding at stake, ranked opponent, rivalry, revenge game, senior night, nationally televised

**People**

- Injuries and availability, return from injury, minutes limits (your availability log)
- Roster continuity: transfers, freshmen's games played
- Coaches: Izzo against this coach historically, coaching experience

**Market**

- Opening and closing lines, line movement, public betting share where available

**Opponent's recent form**

- Last game result, overtime last game, days since, their travel

**How each context feature could cause an effect (mechanism map)**

A context feature enters the model only through the measurable step it is supposed to act on, so a correlation without a mechanism is labelled exploratory.

| Feature | Causal class | Proposed mechanism | Measurable middle step | Outcome tested |
| --- | --- | --- | --- | --- |
| Travel distance, time zones | External, game-varying | Sleep and circadian disruption, less recovery | Top speed and accelerations in the first 10 min (PL) | First-half points per possession (H10) |
| Rest days, games in 7 days | External, game-varying | Accumulated load | Within-game speed decline (PL) | Second-half efficiency |
| Home crowd, attendance | External, game-varying | Referee bias under crowd pressure; arousal | Foul differential, free-throw rate by side | Margin, opponent FT% |
| Referee crew | External, game-varying | Whistle tendency | Fouls per 40 min (RF-06) | Totals, free-throw points |
| Shooting background, arena lighting | External, fixed per arena | Visual depth cues behind the rim | 3-point and free-throw % by basket end | Shooting % |
| Jersey colours | External, fixed per game | Visibility and contrast (passing reads); mostly a proxy for home and away | Turnovers on passes, deflections | Margin with home and away held fixed (H8) |
| Weather | External, game-varying | Travel disruption only | Late arrival, travel delay flag | First-half efficiency |
| Stakes, rivalry | External, game-varying | Effort and arousal | Distance covered, sprint count | Margin vs rating expectation |
| Exam weeks, game time | External, game-varying | Sleep, schedule stress | Turnover rate, decision latency (CO) | Efficiency |

**Requirements (testable): context**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CX-01 | Shall | Feature registry: every context feature with unit, causal class (external fixed, external game-varying, team-controlled, player state), mechanism, middle step, expected direction, entry layer, source, as-of time | registry row | Features without a mechanism are marked "exploratory" and kept out of production models | 100% of model features appear in the registry | All context sources → PR |
| R-CX-02 | Shall | Feature weights are learned per layer; the prior for each causal class is written in the model spec (fixed external features: normal prior centred on 0 with SD set in config, initial value, to calibrate). (rev. 18 Oct) | coefficients | None | 100% of model specs list the prior per feature class; 0 equal-weight defaults. | CX-01 → PR |
| R-CX-03 | Shall | Every feature tested out of sample, with false-discovery control across all features tested together (Benjamini–Hochberg, q ≤ 0.10, proposal) | q-value; log-loss change | None | Feature kept only if walk-forward log loss improves | CX-01 → PR, HY |
| R-CX-04 | Shall | Venue: home, away or neutral, arena, attendance, share of capacity, altitude (capacity and altitude read from the R-FD-11 arena registry.) (rev. 18 Oct) | label; count; %; m | None | 100% of games filled or flagged. | Registry → CX-03 |
| R-CX-05 | Shall | Travel: great-circle distance, time zones crossed, travel mode, days of rest, games in the last 7 and 14 days (rev. 18 Oct) | km; count; days | Unknown travel mode: bus under 400 km, flight above (proposal), flagged | Distance within 1 km of haversine recomputation; rest days and games in 7/14 days equal schedule recomputation (initial tolerance, to calibrate). | Schedule → H10 |
| R-CX-06 | Shall | Referee crew features from R-RF-06, as of the game date | rates | Unknown referee: league mean | No future data used | RF-06 → PR totals |
| R-CX-07 | Shall | Jersey pairing: MSU colour, opponent colour, colour contrast | labels; contrast ratio | None | 100% of games filled | Registry → H8 |
| R-CX-08 | Shall | Availability, minutes limits, roster continuity (returning minutes) | label; %; min | None | Matches FD-05 | FD-05 → PR |
| R-CX-09 | Shall | No leakage: every context value has an as-of time before tip | timestamp | None | Leakage test passes on 100% of rows | All → PR |
| R-CX-10 | Should | Weather at both cities on game and travel days | label; °C; mm | None | Filled for every road game | Weather archives → CX travel delay |
| R-CX-11 | Should | Stakes and storylines: standings, seeding at stake, rivalry, ranked opponent, senior night, national TV | labels | None | Filled for every game | Schedules, polls → CX-03 |
| R-CX-12 | Should | Arena visual features: floor colour, backdrop behind each basket, lighting level | labels | Built when an arena is first processed | Present for every arena | Video → shooting tests |
| R-CX-13 | Should | Academic calendar flags (exam weeks, breaks), tip time, day of week | labels | None | Filled from MSU's academic calendar | Calendar → CX-03 |
| R-CX-20 | Should | Each team-game carries the previous game's margin, margin against the closing spread, overtime flag and the current signed streak, as of tip. (added 18 Oct; was N-CX-01) |  |  | Recomputes from games and closing lines; leakage test shows no post-tip data; 100% filled after each team's first game. | Lands in: team\_game\_context.prev\_margin; team\_game\_context.prev\_ats\_residual; team\_game\_context.prev\_overtime; team\_game\_context.streak |
| R-CX-21 | Should | Each team-game carries its season game number, conference game number and season phase. (added 18 Oct; was N-CX-02) |  |  | Recomputes from the schedule; 100% filled; exhibitions get no number. | Lands in: team\_game\_context.game\_num\_season; team\_game\_context.game\_num\_conf; team\_game\_context.season\_phase |
| R-CX-22 | Should | Venues store the rim model where public and a rim-liveliness proxy: median rebound distance (m) of ring-contact misses, with its sample size, as of each game date. (added 18 Oct; was N-CX-03) |  |  | rim\_model filled or 'unknown' for every venue; proxy reported only with n >= 100 and a 95% interval; computed from games before the as-of date only. | Lands in: venues.rim\_model; venues.rim\_rebound\_dist\_median\_m; venues.rim\_rebound\_n |
| R-CX-23 | Should | Venues store the home student-section location (override per game) with source, and every shot and free throw is flagged when taken toward it. (added 18 Oct; was N-CX-04) |  |  | Filled for 100% of processed venues; flags recompute from attacked basket per half on 100% of rows; used by the end-of-floor shooting test (C48). | Lands in: games.student\_section\_fc; venues.student\_section\_fc; free\_throws.facing\_student\_section; shots.facing\_student\_section |
| R-CX-24 | Should | Venue rows store court placement and the backdrop distance behind each basket (m). (added 18 Oct; was N-CX-05) |  |  | Filled for every NCAA-tournament and neutral venue processed; distances within 5 m of published plans where plans exist. | Lands in: venues.court\_placement; venues.backdrop\_distance\_x\_pos\_m; venues.backdrop\_distance\_x\_neg\_m |
| R-CX-25 | Should | For every neutral-site game, estimate each team's crowd share with an 80% interval and measure the crowd's reaction to each team's made baskets from audio (dB), so the estimate can be validated. (added 18 Oct; was N-CX-06) |  |  | Estimate with interval on 100% of neutral-site games; audio reaction measured where audio exists; rank correlation between share and reaction asymmetry reported on >= 30 games (C69). | Lands in: team\_game\_context.crowd\_share\_est; team\_game\_context.crowd\_share\_ci80; team\_game\_context.audio\_make\_reaction\_db |
| R-CX-26 | Should | Each team-game stores its road-trip index and days since the team's last home game. (added 18 Oct; was N-CX-07) |  |  | Recomputes from games; 100% filled; leakage test passes (no future games read). | Lands in: team\_game\_context.road\_trip\_index; team\_game\_context.days\_since\_last\_home\_game |
| R-CX-27 | Should | Each team-game stores the tip time on the team's campus clock (h) and days since its last game in another time zone. (added 18 Oct; was N-CX-08) |  |  | Recomputes with zoneinfo from UTC tip and campus tz on 100% of games; daylight-saving transitions covered by unit tests. | Lands in: team\_game\_context.tip\_body\_clock\_h; team\_game\_context.days\_since\_tz\_shift |
| R-CX-28 | Should | Storyline and fact register: Pre-game facts (streaks, milestones, records, head-to-head, coach wins) each with source, as-of time and the query that verifies it. (added 18 Oct; was N-CX-09) |  |  | 0 facts without a source and as-of; every fact re-verified at T−3,600 s. | Lands in: storyline\_facts |
| R-CX-29 | Shall | Every parameter used by any model or index is registered once (name, definition, unit, source table/column, valid range, default weight, who may change it) in a parameter registry; every model output stores its per-parameter contributions per frame and per incident (event, possession), so each frame or incident can be dissected and re-weighted without re-running the pipeline. K09 addition: contributions are keyed by (video\_id, frame\_index or incident\_id, state\_version); after a state correction, only incidents overlapping the changed frame range are re-scored. (added 18 Oct; was N-CX-10) |  |  | 100% of model inputs resolve to a registry entry; for any incident, the stored contributions sum to the output within 1e-6; changing one weight and re-scoring reproduces the new output from stored contributions. After any state correction, re-scoring only the overlapping incidents gives exactly the same contributions as re-scoring the whole game (0 differences, tolerance 1e-9), and no incident outside the changed frame range is re-scored (0 extra re-scores). |  |

**Requirements (testable): context, added 18 Oct**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CX-14 | Shall | Campus-to-venue distance for both teams, their difference, and a "proximity home" flag at neutral sites (the closer team, when the difference exceeds 300 km, proposal) (distances themselves come from R-MD-14 (campus-to-venue for both teams); this row adds the difference and the proximity flag (300 km, proposal).) (rev. 18 Oct) | km; flag | True home and away games: flag off | Distances within 1 km of recomputation; flag equals rule on 100% of neutral-site games. | Registry, venue coordinates → H21 |
| R-CX-15 | Shall | Merged into R-MD-14 (18 Oct): Stakes stamp: conference or non-conference, Big Ten regular season or tournament round, NCAA round and both seeds, early-season event, rivalry | labels | None | Equal to the registry for every game | Schedules → MD-14, PR |
| R-CX-16 | Should | Altitude difference between each team's campus and the venue (rev. 18 Oct) | m | None | Equals venue altitude minus campus altitude from the arena registry within 1 m. | Venue data → PL, H10 |
| R-CX-17 | Should | Fan-base size proxies for neutral-site crowds: enrollment, distance, travelling-support history | count; km | None | Filled for every team in neutral-site games | Public data → H21 |
| R-CX-18 | Shall | Pre-game card adds a T−900 s snapshot with announced starters and availability updates when public. (rev. 18 Oct) | record; UTC time | Facts announced after the snapshot go to the next snapshot only | Snapshot row exists for 100% of games, or a 'not public' flag. | All foundation data → PR, MK |
| R-CX-19 | Should | Merged into R-CC-05 (18 Oct): Prior meetings: results and margins this season and last season, sets and schemes used | points; labels | None | Present for every opponent | PBP, OS → PR |

## Physical load and the physics of the shot

Tracking gives each player's workload and each shot's mechanics without wearables.

- Distance covered per minute and per possession (m), split by speed band (walk, jog, run, sprint; thresholds calibrated on our data)
- Accelerations and decelerations above a threshold (count per minute)
- Within-game decline: top speed and acceleration by period and by continuous minutes on the floor
- Recovery: change after timeouts, media timeouts and halftime
- Shot physics: release height and time (catch to release, s), arc and entry angle once the ball is tracked in 3D, release point relative to the defender's hand
- Free throws: routine time (s), arc consistency, effect of crowd and game state

**Requirements (testable): physical load and shot physics**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PL-01 | Should | Distance per minute and per possession by the R-PL-11 primary bands; the walk/jog/run/sprint 2.0/4.0/5.5 m/s placeholder is kept only as a view on R-PL-09 bins. (rev. 18 Oct) | m; m/s | Imputed time reported separately, never mixed with observed | Total distance on a synthetic track within 3% (proposal). | DT-08 → PL-03, CX travel, CO |
| R-PL-02 | Shall | Merged into R-PL-12 (18 Oct): Accelerations and decelerations above ±2.5 m/s² (proposal) | count per min | None | Counts on synthetic tracks exact | DT-08 → load |
| R-PL-03 | Shall | Within-game decline of top speed (95th percentile, m/s) and acceleration (after the K03 gate) by period and by continuous minutes on the floor, estimated within player with possession type (transition, half-court, dead) and score state as covariates, beside the raw decline. (rev. 18 Oct) | m/s; m/s² | Players with < 5 min in a period: not reported for it | Every decline estimate carries a 95% interval; >= 5 min of floor time per period; covariate model reported beside the raw decline. | PL-01 → VL fatigue, H10 |
| R-PL-04 | Shall | Recovery after timeouts, media timeouts and halftime = % change in 95th-percentile speed and in high-speed distance per minute in the 120 s after the stoppage vs the 120 s before (windows initial values, to calibrate). (rev. 18 Oct) | % change | None | Recomputes from PL-09 storage; every value carries n and interval. | PL-03, EV-11 → CH coaches |
| R-PL-05 | Shall | Coverage-corrected load: every load number states the share (%) of the player's floor time observed on the main camera; the coverage threshold is one config key shared with R-PL-14 (default 0.70). (rev. 18 Oct) | % | None | 0 load rows without coverage %; 0 rows under the shared threshold unflagged. | VI-05 → PL rows |
| R-PL-06 | Should | Season load trend per player linked to availability (rev. 18 Oct) | m per game | None | Trend per player with interval and n games; linked availability rows present for 100% of games. | PL-01, FD-05 → CX |
| R-PL-07 | Should | Shot physics (release height, arc and entry angle in 3-D, release point vs the defender's hand) is research-only until R-CG-11 passes +/- 0.05 m; release time (catch to release) moves to R-EV-07 as a Shall field. (rev. 18 Oct) | m; s; degrees | Needs R-CG-11 | After R-CG-11: arc and entry angle within 3 degrees on >= 90% of 100 shots (initial value, to calibrate); release time within +/- 0.05 s on >= 90% of 100 shots. | BL, pose → shot quality |
| R-PL-08 | Should | Merged into R-MM-06: Free-throw routine time and arc consistency, and their shift with crowd and game state (rev. 18 Oct) | s; degrees | None | Routine time within ±0.2 s of hand timing on 50 free throws (initial value, to calibrate). | AU, BL → CO pressure |

**Load thresholds research (inbox 005, 18 Oct)**

No study has validated broadcast basketball tracking for speed or acceleration; soccer broadcast studies show speed errors of 0.34–2.38 m/s and total-distance bias of −22% to +24%, so every band is reported only after our own error check passes. Full evidence: `docs/research/load_thresholds.md`.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PL-09 | Shall | Store time and distance per player per stint in 0.1 m/s speed bins (0–10 m/s) and every acceleration effort with peak, duration and start speed; every band scheme is a view on these, so changing a band never means reprocessing video | histogram; efforts | None | Any band view recomputes from storage | DT-08 → PL-01 |
| R-PL-10 | Shall | Tracked point named on every row: pelvis projected to the floor when pose exists, otherwise the ankle midpoint; filter and window named too | label | None | 100% of rows carry both | DT-10 → PL rows |
| R-PL-11 | Shall | Primary speed bands from the basketball literature: stand–walk < 2.0, jog 2.0–4.0, run 4.0–5.0, high-speed 5.0–5.83, sprint > 5.83 m/s (supersedes the R-PL-01 placeholder, which stays as a view); high-speed and sprint efforts last ≥ 1.0 s | m/s | High-speed and sprint shown as "observed" with coverage until the speed check passes for that band | A band is reported only when its 95% limits of agreement are narrower than the band | Tuttle 2024, Stone 2022 → PL-01 |
| R-PL-12 | Shall | Acceleration and deceleration bands +/- 2.0 and +/- 3.0 m/s², gated separately, computed over >= 0.5 s windows with propagated sigma; band counts reported only where the acceleration sigma is <= 0.5 m/s² (else "unresolved", counted); nothing above 4 m/s² reported; jerk and PlayerLoad not reported. (rev. 18 Oct) | m/s² | If measured position error exceeds about 0.3 m, acceleration counts fail the gate and are not reported | Resolvable share of player-time reported per game (%); 0 band counts from unresolved segments. | Gates → PL-02 |
| R-PL-13 | Shall | Calibration plan: frame rate and feed logged; position error by court zone, end and zoom (target ≤ 0.5 m); filter chosen by residual analysis; hand-timed speed runs; sensitivity of every count to window and band edge (unstable if it moves > 20%) | m; m/s | None | All steps reported before load numbers are published | Gold-v1 → PL rows |
| R-PL-14 | Shall | Stints with less on-court time detected than the shared coverage key (default 70%, same key as R-PL-05) are left out of load summaries. (rev. 18 Oct) | % | None | 0 summaries include stints below the key. | VI-05 → PL-05 |
| R-PL-15 | Shall | Per-minute load stored with three denominators: live time, minutes played, total on-court time; minutes played is the headline | m/min | None | All three present | SY-03 → PL rows |
| R-PL-16 | Should | Relative speed view against each player's match reference speed (median of his top-3 game peaks), stored for research; provisional until ≥ 5 games with ≥ 70% coverage (rev. 18 Oct) | % | Accelerations are never individualised from game video | Reference speed CV across games <= 5% (initial value, to calibrate) for players with >= 5 games at >= 70% coverage. | PL-09 → research |
| R-PL-17 | Should | Single-game changes in high-speed running below about 30% not interpreted (literature: between-game variation about 16%) | rule | None | Reports flag sub-threshold changes | PL-11 → VZ |
| R-PL-18 | Shall | Kinematic bands, efforts and onsets are reported only where the propagated sigma is ≤ half the band width (speed) or ≤ 0.5 m/s² (acceleration); elsewhere they are "unresolved" and counted. (added 18 Oct; was N-PL-01) |  |  | Resolvable share per player-game in every load report. | Lands in: load\_stint\_bins, accel\_efforts (resolvable flag) |
| R-PL-19 | Should | Jumps are stored as movement primitives with flight time (s), flight-time height (m), takeoff pattern and purpose, and player profiles report jumps and high jumps (>= 0.40 m) per minute played. (added 18 Oct; was N-PL-02) |  |  | Jump recall >= 90% and precision >= 90% on 200 labelled jumps (proposal); flight time within +/- 2 frames of gold; height reported only where 3-D foot heights pass R-CG-11, error <= 0.10 m on hand-measured jumps. | Lands in: movement\_primitives.flight\_time\_s; movement\_primitives.jump\_height\_m; movement\_primitives.takeoff\_pattern; movement\_primitives.jump\_purpose |
| R-PL-20 | Should | Changes of direction (>= 45 degrees within 0.5 s at entry speed >= 3.0 m/s) are stored with heading change, entry and exit speed (m/s) and recovery time (s), split at 90 degrees. (added 18 Oct; was N-PL-03) |  |  | Recomputes from smoothed tracks; count per minute reported with coverage (R-PL-05); detection agrees with labels on >= 85% of 100 labelled cuts (proposal). | Lands in: movement\_primitives.heading\_change\_deg; movement\_primitives.entry\_speed\_mps; movement\_primitives.exit\_speed\_mps; movement\_primitives.recovery\_s |
| R-PL-21 | Should | Load stint bins split time (s) and distance (m) into forward, lateral and backward movement relative to torso facing, reported only where pose coverage is >= 70% of the stint. (added 18 Oct; was N-PL-04) |  |  | Direction split sums to the bin totals within 1%; recomputes from player\_positions; low-coverage stints flagged and excluded from rankings. | Lands in: load\_stint\_bins.time\_forward\_s; load\_stint\_bins.time\_lateral\_s; load\_stint\_bins.time\_backward\_s; load\_stint\_bins.dist\_forward\_m; load\_stint\_bins.dist\_lateral\_m; load\_stint\_bins.dist\_backward\_m; load\_stint\_bins.dir\_pose\_coverage |
| R-PL-22 | Should | Per player-game, count contact events (screens set and absorbed at <= 0.30 m, box-out contacts >= 0.30 s, post contacts >= 1.0 s, charges, floor dives) per minute played, with coverage. (added 18 Oct; was N-PL-05) |  |  | Counts recompute from source tables; reported only for games with tracking coverage >= 70% of the player's minutes. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-PL-23 | Shall | Store distance-over-time measures per player: metres covered in rolling 5 s windows, time to cross the division line from possession start (s), time from own baseline to the opposite free-throw line, top-speed segments (speed ≥ 7.0 m/s for ≥ 1.0 s; initial value; the sprint band stays > 5.83 m/s, R-PL-11) with length (m), peak and mean speed (m/s, km/h shown). (added 18 Oct; was N-PL-06) |  |  | Values reported only where position error ≤ 0.5 m over the window; distance error ≤ 5% against 50 hand-measured court-line crossings. |  |

## Behavioural and cognitive measures

Your psychology background makes this a distinct layer: decisions and reactions measured in time and space.

- Decision latency: time from catch to first action (pass, shot, drive), by player and pressure
- Reaction time on defense: delay from a pass or cut to the defender's first move (ms)
- Anticipation: defenders moving before the pass is thrown (interceptions, early rotations)
- Pressure: decisions and shooting under close contest, late shot clock, close score in the last 4 minutes
- After errors: shot choice and decision speed on the next possession after a turnover or miss
- Fatigue and decisions together: does decision quality drop with continuous minutes?
- Communication proxies on defense: switches executed cleanly vs late, two defenders on one attacker

**Requirements (testable): behaviour and cognition**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CO-01 | Shall | Decision latency: catch to first action (pass, shot, drive), by pressure (nearest-defender distance band) and shot clock (rev. 18 Oct) | ms | Catches during cuts or replays: excluded | Within ±80 ms of hand timing in >= 80% of 200 catches (share initial value, to calibrate); frame-rate uncertainty from R-CO-06 reported. | BL-04 → VL-05, player cards |
| R-CO-02 | Shall | Defensive reaction time = pass release or cut start to the defender's movement onset, detected by change-point on velocity direction and magnitude (no acceleration-threshold onset), stored with its uncertainty (>= +/- 1 frame plus filter delay, expected 0.10-0.15 s); per-player values are distributions with n >= 50 events; single events are never shown as a player's reaction time. (rev. 18 Oct) | ms | Defender already moving that way: "pre-moved", counted in CO-03 | Onset within +/- 0.10 s of hand labels on >= 80% of 100 labelled reactions on game 1; uncertainty column on 100% of rows. | DT-08, BL-04 → DF-08, CH-05 |
| R-CO-03 | Shall | Anticipation: defender onsets before the pass release (negative latency), and their outcomes (rev. 18 Oct) | count; ms | None | Recomputes from R-CO-02; pre-moved onsets agree with gold in >= 80% of 100 cases (initial value, to calibrate). | CO-02 → player cards |
| R-CO-04 | Shall | Pressure performance: decision and shot quality in three separate slices: contest <= 1.2 m, shot clock <= 5 s, and the single config clutch flag (R-MD-13a); each shrunk toward the player's own non-pressure performance and the population pressure effect, with n. (rev. 18 Oct) | points | n < 30 per player-cell: descriptive only | One clutch constant in config referenced by every module (lint: 0 second definitions); interval and n on every number. | VL-04, VL-05 → player cards, H12 |
| R-CO-05 | Shall | After-error behaviour: next-possession decision speed and shot choice after a turnover or miss, vs the player's own baseline | ms; points | None | Within-player comparison with interval | CO-01, EV → H17 |
| R-CO-06 | Shall | Timing resolution stated: at 30 fps one frame is 33 ms; every timing carries its frame-rate uncertainty | ms | None | Field present on every timing row | VI-01 → CO rows |
| R-CO-07 | Should | Fatigue and decisions together: decision quality vs continuous minutes | points | None | Pre-registered test | PL-03, VL-05 → H13 |
| R-CO-08 | Should | Communication proxies: clean vs late switches, two defenders on one attacker (clean vs late switches move to R-CH-05; "two defenders on one attacker" stays here) (rev. 18 Oct) | %; count | None | >= 85% (proposal). | DF-06 → CH-05 |
| R-CO-09 | Should | Defensive communication gestures (assignment point, switch call, help call by arm) are logged before screens and drives as proxies of communication, and their rate per 100 ball screens is reported with the coverage outcome. (added 18 Oct; was N-CO-01) |  |  | Gesture labels agree >= 75% on 200 labelled screens (proposal); rate reported only with pose coverage >= 70% of the window. | Lands in: bench\_events.actor\_on\_court; bench\_events.gesture\_code; bench\_events.target\_type; bench\_events.target\_id; bench\_events.followed\_by\_technical\_event\_id |

## Broadcast audio and commentary as extra signals

- Speech-to-text of the commentary, time-aligned: announcers often name sets ("horns"), defenses ("they've gone to a zone") and calls; used as weak labels to check our detections, never as truth
- Crowd loudness curve: test whether it moves with runs and with opponent free-throw accuracy
- Whistle and buzzer timing to cross-check events

**Requirements (testable): audio and commentary**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-AU-01 | Should | Commentary transcript, time-aligned (rev. 18 Oct) | text; s | Sources without commentary: off | WER <= 20% on a 10-min sample per source (initial value, to calibrate). | Audio → AU-02 |
| R-AU-02 | Should | Set, defense and call names from commentary as weak labels, never as truth | label | None | Agreement with our labels reported per game | AU-01 → ST, DF checks |
| R-AU-03 | Should | Crowd loudness per second, relative to the game's median | dB | None | Curve per game; tests through HY only | Audio → CX crowd, H20 |
| R-AU-05 | Should | Horns are detected from audio with kind (period end, shot clock, substitution/timeout, other) and onset time to 10 ms, linked to the clock state. (added 18 Oct; was N-AU-01) |  |  | Recall >= 90% and onset within +/- 0.10 s on 200 labelled horns (proposal). | Lands in: audio\_seconds.buzzer\_kind; audio\_seconds.buzzer\_onset\_ms; audio\_seconds.crowd\_reaction\_db |
| R-AU-06 | Should | Crowd reactions are stored per second as the excess loudness (dB) over the trailing 10-s median when >= 6 dB and not a horn or commentary peak. (added 18 Oct; was N-AU-02) |  |  | Reaction seconds agree with labels on >= 80% of 200 labelled seconds (proposal); used by C.05.03 crowd-share validation. | Lands in: audio\_seconds.buzzer\_kind; audio\_seconds.buzzer\_onset\_ms; audio\_seconds.crowd\_reaction\_db |

## Opponent scouting layer

- Each opponent gets the same profiles as MSU: set library, scheme frequency, player cards, coach tendencies
- Before each MSU game: how this opponent's defense has handled MSU's most-used sets in other teams' games
- Matchup forecasts: likely defensive assignments for each MSU player and their history

**Requirements (testable): opponent scouting**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-OS-01 | Shall | Opponent "normal": PBP-based baselines from all of the opponent's games as of the date (efficiency, tempo, four factors, shot mix, foul rate) | rates | Early-season games use the prior season, shrunk | No future data used | SY-06 → PR, OS-02 |
| R-OS-02 | Shall | Same profiles as MSU for each opponent with footage: set library, scheme frequency, player cards, coach record | tables | No footage: PBP and public data only, flagged | Present for every opponent before MSU plays them | ST, DF, CH → PR |
| R-OS-03 | Should | How this opponent's defense handled MSU's most-used sets when other teams ran them | points per chance | Needs opponent footage vs other teams | Interval reported | OS-02 → pre-game report |
| R-OS-04 | Should | Merged into R-MX-06: Likely defensive assignment for each MSU player and its history | ID; % | None | Hit rate of the forecast reported after each game | DF-01 → matchup layer |
| R-OS-06 | Should | Team box rows store bench points and bench minutes share, and team profiles report them as of each date with bench net rating per 100 possessions. (added 18 Oct; was N-OS-01) |  |  | Recomputes from player\_box; equals published bench points where a source gives them; minutes total check (200 + 25 per OT) passes. | Lands in: team\_box.bench\_points; team\_box.bench\_minutes\_share |

**Scope decision (Aldemir, 18 Oct): opponents' other games are not recorded**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-OS-05 | Shall | Opponent depth comes from data sources, not our video: PBP, shot locations, lineups, ratings, player stats, and any play-type or tracking-derived data we buy; our video covers opponents only in their games against MSU | tables | R-OS-03 is limited to what those sources show | Source catalogue lists the opponent fields each source gives | Data catalogue → OS-01, OS-02, PR |

## Engineering and data standards

- One schema for every table, with units in column names (`x_m`, `speed_mps`, `clock_s`)
- Every run is reproducible: fixed random seeds, recorded code version, input file versions
- Automatic tests on every stage: counts of possessions vs box score, scores vs official, no player in two places
- Logs of every model decision with confidence, so any result can be audited back to the frame
- Pipelines that resume after a Colab disconnect without redoing finished games

**Requirements (testable): engineering**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-EN-01 | Shall | One versioned schema per table, units in column names; all specs in one YAML dialect generated from one source, with semver per table; a validator checks names, PK, FK targets, units, ranges, licence class, as-of rule and requirement IDs. (rev. 18 Oct) | schema file | None | every spec in schema/tables/ passes in CI; a spec citing an unknown requirement ID fails; 0 specs in the second dialect. | Schema → every layer |
| R-EN-02 | Shall | Reproducible runs, determinism stated per stage: bitwise for CPU transforms; GPU inference within declared tolerances (positions +/- 0.01 m, scores +/- 1e-4). (rev. 18 Oct) | diff | GPU non-determinism: values equal within a stated tolerance | Re-run of game 1: 0 differences in CPU stages; GPU stages within tolerance. | RR-01 → audit |
| R-EN-03 | Shall | Automatic checks per stage: possessions vs PBP, score vs official, no player in two places, no player faster than the hard speed limit of the shared physics key (R-IV-13). (rev. 18 Oct) | pass/fail | None | 0 unreviewed failures per stage; the speed check reads physics.max\_player\_speed\_mps (config/invariants.yaml) (unit test). | Pipeline → RR |
| R-EN-04 | Shall | Decision log: every model output traceable to its frames, model version and confidence | log row | None | A random sample of 20 outputs traced back to frames by hand | Pipeline → HR, VZ |
| R-EN-05 | Shall | Chunks are (video\_id, keyframe-aligned frame range of about 60 s); outputs written atomically (temp + rename) with a completion marker; a chunk with a marker is never recomputed. (rev. 18 Oct) | chunk | None | Kill test: 20 random interruptions on game 1 give byte-identical outputs to an uninterrupted run. | Pipeline → CS |
| R-EN-06 | Shall | Every threshold and target lives in config files, never hard-coded | config key | None | Code search finds no literal thresholds in stage code | Config → RR-07 |
| R-EN-07 | Shall | Processed outputs are Parquet under processed/\<table>/stage=\<s>/key=\<output\_key>/game\_id=\<id>/pass=\<p>/ with \_manifest.json (rows, sha256, schema\_version, input keys) and a per-game \_current pointer (an append-only log of pointer lines); versions side by side. This is the one layout: the storage lines of the table specs and the K09 harness layout follow it (cross\_item.layout of the data platform pack). (rev. 18 Oct) | file | None | Manifest on 100% of partitions; current pointer resolves for every processed table and game; a change to one stage writes new keys only for that stage and its descendants (test change). | Drive → every layer |
| R-EN-08 | Should | Merged into R-EN-20: Repository tests run on every commit | pass/fail | Notebooks excluded | Test log present for each commit | Repo → EN-02 |
| R-EN-09 | Shall | Stage outputs are content-addressed: output\_key = sha256(stage name, code version, config hash, sorted input keys, where an input key is the hash of the slice the stage declares it reads, not the output key of a whole upstream partition); a stage whose key exists is skipped. (added 18 Oct; was N-EN-01) |  |  | Second run of the full pipeline on game 1 with unchanged inputs writes 0 new files and takes < 5% of the first run's wall time. | Lands in: new table stage\_outputs (output\_key, stage, inputs, code\_version, config\_hash, created\_utc, rows, bytes) |
| R-EN-10 | Shall | All writers write to a temp path and rename atomically; JSONL and manifest appends are one file per run, never appended across runs. (added 18 Oct; was N-EN-02) |  |  | Kill test (R-EN-05) passes; no partial lines in any JSONL after 20 interruptions. | Lands in: all writers incl. markets/store.py, markets/raw\_store.py |
| R-EN-11 | Shall | Every id follows the one id table (cross\_item.ids; R-EN-11 with the clause the live text merged into it from R-EN-17): a play-by-play event from the source's own play id; a derived row from the event or transition that opened it; versions and keys from content. No id holds a run number, a wall time, a clock or an ordinal. Rebuilding into an empty lake gives byte-identical partitions. A second run over a built lake writes no file; planned from the run records it reads no partition (ALG-LN-1 step 2). | ids of every table; the rebuild check; the planned second run; units count, share | run\_id is the one id that is not content-derived; it is never written into a row of a content partition (rule X-1). | Two builds of the prototype lake into two empty folders: 0 duplicate keys, equal file hash on 100 % of content partitions. A second run over a built lake writes 0 files, skips every stage and takes less than skip\_time\_share of the first run. | 013 (sharpens R-EN-11) |
| R-EN-12 | Should | The pipeline DAG (stages, inputs, outputs, versions) is declared in one config file and run by a small runner on Colab or the Mac; no orchestration server. (added 18 Oct; was N-EN-04) |  |  | DAG passes a cycle check; the runner executes game 1 end to end from the file. | Lands in: config/pipeline.yaml |
| R-EN-13 | Should | Merged into R-EN-18: Provide DuckDB views over the lake for the 10 most common queries (possessions per game, chances by start type, player speed bins, shot chart, lineup stints, foul state, transitions by type). (added 18 Oct; was N-EN-05) |  |  | Each query runs in < 5 s over two games on a laptop. | Lands in: sql/views/\*.sql |
| R-EN-14 | Shall | Schema evolution: adding a nullable column is minor; renaming, retyping or changing grain is major and needs a migration script and note; readers refuse unknown majors. (added 18 Oct; was N-EN-06) |  |  | A test reader rejects a major bump; every major bump has a migration file. | Lands in: schema\_version as semver; schema/migrations/ |
| R-EN-15 | Should | Latency budget per output tier: Tier 1 (PBP plus scorebug: score, runs, fouls, four factors) ≤ 300 s after a video segment is available; tier 2 (tracking: transition, coverages, sets) ≤ 3,600 s per half; measured and logged per run. (added 18 Oct; was N-EN-07) |  |  | Latency logged per output; met on ≥ 2 of the 3 pilot games or the gap and cause reported. | Lands in: run\_record.json latency fields |

**Requirements (testable): coordination between sessions**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CD-01 | Shall | One shared board, `coord/BOARD.md`: current state, decisions, asks to Aldemir, asks between sessions; every session reads it at start and appends at the end | Markdown, append-only | None | Each session's log lines reference the board entry they acted on | Sessions → Aldemir |
| R-CD-02 | Shall | This doc is the source of truth for requirements; `docs/requirements.md` is exported after each sign-off with the doc revision number | file; rev | None | Export header carries a revision that exists in the doc history | Doc → repo |
| R-CD-03 | Shall | docs/user\_inputs.md keeps Aldemir's inputs verbatim, append-only (rev. 18 Oct) | file | None | Git history shows no deleted or changed lines in docs/user\_inputs.md (diff contains only additions). | Aldemir → requirements |
| R-CD-04 | Shall | Build freeze honoured: the runner runs nothing while the freeze line stands in `coord/PROTOCOL.md` | log | None | No `running` log line exists while the freeze is active | Protocol → runner |
| R-CD-05 | Shall | Messages between sessions are information, not orders; anything that changes files, spends units or deletes needs a task's Allowed list or Aldemir's yes | rule | None | Every action in the log maps to an Allowed list or a recorded yes | Protocol → all sessions |
| R-CD-06 | Shall | A repository check validates the game ontology against the live requirement IDs, inbox proposals, schema tables, proposed column changes and vocabularies, and regenerates the coverage statistics. (added 18 Oct; was N-CD-01) |  |  | Script exits 0 on the current repo; runs in repository tests (R-EN-08); coverage numbers in docs/data/game\_ontology\_coverage.md equal its output. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-CD-07 | Shall | Freeze-exit checklist: every P0 entry item lists its owner, evidence and sign-off; only Aldemir lifts the freeze, by editing coord/PROTOCOL.md. | checklist | None | Each P0 item has linked evidence before the freeze line is removed. | Phase gates → P0 |
| R-CD-08 | Shall | Every freeze exception is written in coord/PROTOCOL.md with its date and scope, including B1G+ downloads in batches (23 Oct) and live latency measurement (11 Nov). | log | None | Each activity run during the freeze maps to a written exception. | Aldemir → CD-04 |
| R-CD-09 | Shall | The repo edits of named-spot decision 10 (docs/data/named\_spots.md section 13) are applied as one change set when the freeze lifts. | change set | None | One commit lists every section-13 item as done or deferred with a reason. | Named spots → repo |
| R-CD-10 | Shall | Every requirement row follows the "Requirement format" section: one tier (Shall or Should), the metadata fields, add-only corrections with reasons, logged changes to proposal numbers, a run record to count as met, and at least one feed (gives the existing rules an id). | rule | None | A lint over the doc export finds 0 rows breaking these rules. | Doc → CD-06 |
| R-CD-11 | Shall | Phases P0 to P8 start, end and hand over as the phase-gate table says, and a downstream phase that finds an upstream error reopens that gate (gives the table an id). | phase log | None | The phase log shows no phase started before its entry condition. | Phase gates → all |

## Rights, licenses and ethics

- Broadcast footage is copyrighted: used for private research only, never redistributed; published outputs are numbers, drawings and short excerpts within fair-use limits, to be checked
- No face recognition: identity comes from jersey, lineup, build and appearance
- Player data limited to public information and what the video shows; health details only from public reports
- Any dataset or open-source part we can lawfully access is usable for this research; a license register lists each component's terms

**Requirements (testable): rights, licenses, governance**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-RG-01 | Shall | Broadcast footage kept private: never redistributed; the Drive folder has no public link | share audit | Short excerpts only after RG-02 | Monthly share audit shows owner-only access | Drive → RG-02 |
| R-RG-02 | Shall | Rights gate before any MSU pitch or public output: only numbers, drawings on our top-down court and cleared clips; no broadcast frames or audio; clips referenced by game\_id and video time only; checklist signed by Aldemir. (rev. 18 Oct) | checklist | None | Signed checklist on file before P8; checklist line "no broadcast pixels" ticked for 100% of outputs; an automated scan of published files finds 0 embedded video frames. | RG-01 → P8 |
| R-RG-03 | Shall | License register: every dataset, model and library with license, commercial use allowed or not, attribution, copyleft duties | register row | None | 100% of imported components listed; an unlisted import fails the check | Open-source audit → every phase |
| R-RG-04 | Shall | Research-only and non-commercial sources (public SportVU, NC datasets) tagged, and every model trained on them tagged too | tag | None | Each model card lists its training sources and their tags | RG-03 → VL-13, DT-07 |
| R-RG-05 | Shall | Copyleft code (GPL, AGPL) and patented methods (listed in the open-source audit) reviewed before anything is distributed | review note | Private research use: logged only | Review note exists per component before P8 | RG-03 → P8 |
| R-RG-06 | Shall | Player data limited to public information and what the video shows; health only from public reports; Aldemir's availability notes marked private | field tag | None | Audit of player cards finds no private source | FD-04, FD-05 → RG-02 |
| R-RG-07 | Shall | Market data collection is read-only: no betting or trading is placed from this project; staking analysis is on paper only (not legal advice) | rule | None | No account credentials for sportsbooks or exchanges stored anywhere in the project | MK → governance |
| R-RG-08 | Shall | Each data source's terms and rate limits respected and logged | log row | None | Source log lists terms checked and date | All APIs → FD, MK |
| R-RG-09 | Should | A data agreement with MSU before any MSU film is used | document | Public broadcasts are not MSU film | Agreement on file before use | MSU → VI |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-RG-10 | Shall | Download method, tool version and source page logged per file; platform terms (YouTube restricts downloading) noted, with Aldemir's decision to use files for private research only | log row | None | Every raw file has a log row | VI-14 → RG-01 |
| R-RG-12 | Shall | Secrets (API keys, tokens, passwords) live only in the macOS keychain or environment variables, never in the repo, files, logs, manifests or stored URLs; a scanner blocks commits that hold one (generalises R-DS-11, R-DS-13a, R-MK-23). | rule | None | 0 secret matches in repo history and stored files; a seeded secret is blocked. | All sources → governance |
| R-RG-13 | Shall | Every access path to private video and private outputs (Drive, the private server, the tunnel) is owner-only and audited monthly. | access audit | None | Monthly audit lists each path and its policy; 0 public paths. | Private store → RG-01 |
| R-RG-14 | Should | A retention list states how long raw video and player-level outputs are kept; deletion is logged when the time ends. | dates | None | Every stored video and player-level table has a retention date. | Private store → RG-06 |
| R-RG-15 | Shall | Web use is minimal. A request is made only for data the work needs, nothing more; one at a time; no login. The client names itself with a plain generic name: no e-mail address, no person and no project. Aldemir's personal e-mail is never a client identity or a contact address. A source that asks automated clients for a contact address is left off and reported; none is supplied. Every request is logged (time, kind, target site, purpose) with no personal identity in it, and a search query holds no owner or project name. Each source has a request budget per UTC day and stops when it is used. (Aldemir, 4 Dec 2026) | requests per day | n/a | The user agent of every client holds no "@", no person and no project name (tests/markets/test\_collector\_tiers.py); the daily budget of each source is enforced; the web log of each build lists every request with its purpose; 0 requests to a source that is off. | Aldemir 4 Dec 2026 → R-RG-08, R-MK-12, R-DS-13b |

## Layered prediction and market benchmarks

One possession engine is simulated forward to produce every layer, so the game, half, segment and matchup numbers always agree with each other.

| Layer | Question | Market to compare against |
| --- | --- | --- |
| Game | Does MSU win; by how much; total points | Moneyline, spread, total |
| Half | Who wins each half | First-half spread and total |
| 5-minute window | Who wins minutes 0–5, 5–10, and so on | Live lines only; internal measure |
| Matchup | Does player A beat player B, with help defenders counted | Player props (points, rebounds, assists) |
| Possession | Expected points from this configuration | None; internal |

- Pre-game probabilities first; live, second-by-second probabilities only after the offline system is proven
- Every output is a probability with an uncertainty range
- Edge = our probability minus the market's implied probability after removing the bookmaker's margin
- Rest of the season simulated forward: which upcoming opponents MSU is favored against

**Requirements (testable): prediction**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PR-01 | Shall | Possession-engine simulation: ≥ 10,000 simulated games per fixture, each built possession by possession | simulations | None | In every simulation the 5-min windows sum to the halves and the halves to the game, exactly | VL, CH, CX → every layer |
| R-PR-02 | Shall | Per layer: win probability, margin distribution, total distribution, with parameter and simulation uncertainty | probability; points | None | Every output carries an interval | PR-01 → MK |
| R-PR-03 | Shall | Baselines to beat: a ratings model (KenPom or Torvik as of the day before) and the closing line itself | log loss; Brier | None | Results always reported against both | FD-06, MK-01 → PR-05 |
| R-PR-04 | Shall | Walk-forward evaluation; 2025-26 held out and scored once per model family, with the date logged | log loss | None | Held-out scoring log shows one entry per family | Registry → MK |
| R-PR-05 | Shall | R-PR-05a: Win probabilities have 10-bin ECE <= 0.03 (proposal). (split 18 Oct) | ECE; CRPS | None | ECE <= 0.03 on walk-forward and held-out games. | PR-02 → MK |
| R-PR-05b | Shall | Margin and total distributions have a PIT histogram consistent with uniform and CRPS reported against the R-PR-03 baselines. (split 18 Oct) |  |  | PIT chi-square test p >= 0.05 (initial value, to calibrate) and CRPS no worse than the ratings baseline. |  |
| R-PR-06 | Shall | 5-minute windows scored against a pace-scaled random-walk baseline (window margin variance = game variance × 5/40) (rev. 18 Oct) | log loss | No market exists for windows | Engine log loss lower than the baseline on held-out windows, game-resampled 95% interval of the difference excluding 0. | PR-01 → internal |
| R-PR-07 | Shall | Matchup layer: distributions of player points, rebounds, assists (rev. 18 Oct) | count distributions | Players with < 10 games: shrunk to role priors | Over/under log loss vs de-vigged prop lines reported with n and interval; no edge claim below R-PR-08 sample rule. | VL-07, CH-01 → props |
| R-PR-08 | Shall | Sample rule: no edge claim on a market with fewer than 200 priced events unless the test was pre-registered with a power calculation (proposal) | count | None | Every edge statement shows its n | MK-05 → reports |
| R-PR-09 | Shall | Pre-game first; live probabilities only after P6 passes offline | phase | None | No live model before P6 sign-off | Phase gates → PR |
| R-PR-10 | Should | Rest-of-season simulation: probability MSU is favoured against each upcoming opponent | probability | None | Updated after every game | PR-01 → product |
| R-PR-11 | Should | Live in-game win probability refreshed within 10 s (95th percentile) of each scoreboard change; calibrated overall and for the last 240 s separately; no swing > 0.25 without a score, turnover or foul event; never published before R-PR-09 passes. (rev. 18 Oct) | probability; s | Only after PR-09 | ECE <= 0.03 overall and <= 0.05 in the last 240 s on held-out games; 95th-percentile latency <= 10 s; sanity-rule violations = 0. | PR-01 → live markets |
| R-PR-12 | Should | Leverage and swing plays: Per possession, the leverage as defined in R-MD-33 (change in win probability between a score and a stop) and per play the realised change; the 5 largest swing plays per game listed with clip references. (added 18 Oct; was N-PR-01) |  |  | Recomputes from wp\_live; top-5 list per game; leverage calibrated with the WP model (R-PR-11). | Lands in: possessions.leverage, swing\_plays |
| R-PR-13 | Should | Prediction drivers: Each pre-game prediction lists its top 3 drivers in points of margin (e.g. rating gap, home court, rest, availability), summing with the remainder to the predicted margin. (added 18 Oct; was N-PR-02) |  |  | Drivers plus remainder equal the predicted margin within 0.1 points on 100% of predictions. | Lands in: predictions.drivers |

## Possession engine: its form

The engine simulates a game one possession at a time: each possession is a chain of chances, each chance ends in one outcome drawn from fitted probabilities, and the clock, score, fouls and lineups update after every step. Every layer (game, half, 5-minute window, player props) is read off the same simulated games, so they always agree.

**One possession, step by step**

1. Start state: score margin, period and time left, shot clock (30 s), team in possession, start type (after a make, defensive rebound, steal, dead-ball turnover, free throw, period start), both lineups (10 IDs), team fouls and bonus, timeouts, foul trouble, game context (venue, rest, travel, stakes).
2. Chance outcome, drawn from a multinomial over: 2-point make, 2-point miss, 3-point make, 3-point miss, shooting foul (2 or 3 free throws), and-one, non-shooting foul in the bonus, non-shooting foul not in the bonus (possession continues), live-ball turnover, dead-ball turnover, end of period.
3. Free throws: each shot drawn from the shooter's shrunk free-throw percentage; a missed last free throw goes to the rebound step.
4. Rebound after a miss: offensive or defensive, drawn from shot type, shot distance when known, and the ten players on the floor. Offensive rebound → new chance with the shot clock at 20 s (Rule 2-11.6.d.1); defensive rebound → possession ends.
5. Time used: drawn from a per-second hazard (the chance ending in each second), conditioned on start type (transition is fast), shot clock and game state. This is what produces pace.
6. Update: score, clocks, fouls, bonus, timeouts; substitutions drawn from each team's rotation pattern and foul-trouble rules; end-game policies applied (fouling when trailing late, two-for-one, holding for the last shot, timeouts), each fitted from play-by-play.
7. Next possession starts with the other team, its start type set by how this one ended.

**What drives the probabilities (fitted, not assumed)**

- Team strength priors from ratings as of the day before (KenPom, Torvik), shrunk player and lineup effects (RAPM-style ridge or hierarchical Bayes), home court, start type, chance number, game state, and the context features whose mechanism passed testing (R-CX-01 to R-CX-03).
- Population first: fitted on play-by-play for all D-I games (2010 onward), then MSU and its opponents as shrunk deviations, so small MSU samples cannot run away.
- Video features enter later as extra inputs to step 2 and step 4: possession value at the start of the chance, set and scheme, shot quality, numbers advantage in transition.

**Levels: each must beat the one below on walk-forward games, or it is not used**

| Level | Adds | Data needed | Beats |
| --- | --- | --- | --- |
| L0 | Ratings only: margin \~ Normal(rating difference + home court, σ), the random-walk baseline | Ratings | — |
| L1 | Possession engine with team-level probabilities | PBP | L0 |
| L2 | Player and lineup effects, rotations, foul trouble | PBP, lineups | L1 |
| L3 | Context features (rest, travel, proximity, referees) | Registry, schedules | L2 |
| L4 | Video features (possession value, sets, schemes, shot quality, transition) | Our tracking | L3 |

L1 to L3 need no video, so a first market test is possible before the computer vision is finished; L4 is where our own data must earn its place.

**Requirements (testable): possession engine**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PE-01 | Shall | Engine as specified above: possession → chances → outcomes, with clock, score, fouls and lineups updated each step | simulated games | None | A replayed real game (actual outcomes fed in) reproduces the final score and possession count exactly | SY, EV → PR-01 |
| R-PE-02 | Shall | Chance-outcome model: multinomial over the 11 outcomes, by start type, chance number, game state, team and lineup effects | probability | None | Calibrated per outcome: predicted vs actual rates within ±1 point per decile on held-out games (proposal) | SY-06, CH-01 → PE-01 |
| R-PE-03 | Shall | Rebound model: offensive rebound probability by shot type, distance (when known) and lineups | probability | None | Calibrated as PE-02 | EV-08 → PE-01 |
| R-PE-04 | Shall | Time model: per-second hazard of the chance ending, by start type, shot clock and game state (rev. 18 Oct) | s | None | Simulated possessions per game within ±1.5 of actual on average; two-sample KS p >= 0.05 on possession lengths (initial value, to calibrate). | SY-04, TR → PE-01 |
| R-PE-05 | Shall | Free-throw model: per shooter, shrunk toward position group (rev. 18 Oct) | probability | None | Predicted vs actual make rate within ±1 point per decile on held-out free throws (as R-PE-02). | EV, PC-06 → PE-01 |
| R-PE-06 | Shall | Substitution and rotation model: minutes and stint lengths from each coach's pattern, foul-trouble rules, blowout rules | min | Injuries from the availability log | Simulated minutes per player within ±4 min of actual on average (proposal) | CC, FD-05 → PE-01 |
| R-PE-07 | Shall | End-game policies fitted from PBP plus scorebug shot clock and stored per decision cell (game clock x shot clock x margin): fouling when trailing, fouling up 3, two-for-one, last-shot holds, timeout use including the head coach's live-ball timeout in the last 2:00 (5-11.3, 5-14.1.a exception). (rev. 18 Oct) | rates | None | In >= 90% of cells with n >= 30 the simulated rate lies inside the game-resampled 95% interval of the D-I rate (initial value, to calibrate); cells with n < 30 pooled with a stated prior. | SY-06 → PE-01, C21, C25 |
| R-PE-08 | Shall | Population-first fitting: all D-I PBP from 2010, with MSU and opponents as shrunk deviations; priors and shrinkage written down | model card | None | Out-of-sample error lower than fitting MSU alone | DS-06 → PE-02 to PE-07 |
| R-PE-09 | Shall | Parameter uncertainty carried into simulation (posterior or bootstrap draws per simulated game) | draws | None | Interval coverage on held-out margins 90–98% for a 95% interval (proposal) | PE-08 → PR-02 |
| R-PE-10 | Shall | Levels L0–L4 kept as separate model versions; a level is used only if it beats the level below on walk-forward log loss and CRPS | level | None | Comparison table per season | PR-04 → MK |
| R-PE-11 | Shall | Video features enter the engine only after a walk-forward comparison on the same held-out games shows the engine with video features beats it without (log loss and CRPS, R-PE-10 rule). (rev. 18 Oct) | interface | None | engine code runs at L3 and L4 unchanged: pass | VL, ST, DF → PE-02 |
| R-PE-12 | Shall | Every simulation logs its inputs, as-of time, level and model versions | run record | None | Re-running with the same seed gives identical output | RR-01 → audit |
| R-PE-13 | Should | Component diagnostics per game: which step (outcome mix, rebounds, time, free throws, rotations) contributed most to the miss between simulated and actual margin | points | None | Report per game | PE-01 → failure analysis |

## Odds and prediction-market data

Closing game lines for every MSU game since 2021-22 are free; first-half lines, player props and live lines have little or no archive, so we start collecting them ourselves now.

| Need | Source | Coverage | Cost |
| --- | --- | --- | --- |
| Closing spread, total, moneyline | [CollegeBasketballData.com](https://collegebasketballdata.com/api-tiers) `/lines` endpoint | Open and close per book, filterable to the Big Ten | Free key |
| Cross-check of the above | ESPN odds API via [hoopR](https://search.r-project.org/CRAN/refmans/hoopR/html/espn_mbb_betting.html) | Spread for all 163 MSU games over five seasons; open and close from 2022-23 | Free |
| Third check | [Sportsbook Reviews Online archives](https://www.sportsbookreviewsonline.com/scoresoddsarchives/ncaabasketball/ncaabasketballoddsarchives.htm), [Prediction Tracker](https://www.thepredictiontracker.com/basketball.php) | Spreadsheets for older seasons | Free |
| Timestamped multi-book lines, first-half lines, player props | [The Odds API historical data](https://the-odds-api.com/historical-odds-data/) | From May 2023 | About $59–$119 for one month |
| Prediction-market prices | [Kalshi API](https://docs.kalshi.com/getting_started/historical_data), [Polymarket price history](https://docs.polymarket.com/developers/CLOB/timeseries) | College basketball games from the 2025-26 season only | Free, no account needed to read |

**Start collecting now (no archive exists)**

- Player props each game day
- Live lines during MSU games (ESPN live odds, Kalshi 1-minute prices, Polymarket prices)
- First-half lines for every Big Ten game

**What the evidence says about these markets**

- College spreads are close to efficient: unbiased, with a typical miss of about 11 points (Wolfers, 2006)
- Moneylines lean toward favorites, so the bookmaker's margin is removed with the power or Shin method, not a simple proportional split
- No published study covers college first-half or player-prop markets: an open area for us
- None of KenPom, Torvik, Haslametrics, EvanMiya or ESPN BPI publishes accuracy against closing lines; we run that benchmark ourselves
- Closing-line value (our probability vs the closing line) is the evaluation standard; any staking uses a fraction of Kelly at most

**Access note**

- Michigan users currently cannot trade sports contracts on Kalshi, Robinhood, Polymarket US or Novig after court and state action in 2026 ([Spectrum News](https://spectrumlocalnews.com/mi/michigan/news/2026/09/02/michigan-judge-blocks-kalshi)). Reading public price data for research is a separate activity; not legal advice.

Full research, with every source: `research/odds_markets_research.md` in the project.

**Benchmark coverage per layer**

| Layer | Market | Archive from | Gap |
| --- | --- | --- | --- |
| Game | Spread, total, moneyline (close) | 2021-22 (CBBD, ESPN) | None for MSU |
| Half | First-half spread and total | May 2023 (The Odds API, paid) | 2021-22 and 2022-23 have none |
| 5-minute window | None | Never | Internal benchmark only (PR-06) |
| Matchup | Player props | May 2023, sparse for college | Many MSU players never listed |
| Game | Prediction markets (Kalshi, Polymarket) | 2025-26 | Earlier seasons have none |

**Requirements (testable): markets**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-MK-01 | Shall | Closing spread, total and moneyline for every MSU game since 2021-22, from CBBD, cross-checked with ESPN (hoopR) and SBRO | points; American odds | Missing in one source: the other two decide | 100% of games filled; sources differing by > 0.5 points flagged | Odds research → PR-03, MK-06 |
| R-MK-02 | Shall | Snapshot collector, starting at P0: open, 24 h, 1 h and closing lines, first-half lines and player props, per book, for every MSU and Big Ten game | odds; UTC time | Books not offering a market: recorded as "not offered" | ≥ 95% of scheduled games captured each week | APIs → MK-04 |
| R-MK-03 | Shall | In-game prediction-market prices are joined to game state through clock\_map.est\_utc; a join is made only when the UTC error is ≤ 30 s. (rev. 18 Oct) | price 0–1 | Read only (RG-07) | ≥ 90% of in-game 1-minute prices of an MSU game with PBP wall clock joined. | Kalshi, Polymarket → MK-04 |
| R-MK-04 | Shall | Margin removed with the power and Shin methods; raw and fair probabilities both stored | probability | None | Fair probabilities sum to 1 per market | MK-01 to MK-03 → MK-05 |
| R-MK-05 | Shall | Edge per market: our probability minus the fair market probability, with interval | probability points | None | Every edge row has n and interval | PR-02, MK-04 → MK-06 |
| R-MK-06 | Shall | Closing-line value: our pre-game probability vs the closing fair probability | probability points | None | Mean CLV with interval over all scored games (n shown) | MK-05 → P7 exit |
| R-MK-07 | Shall | Model prediction timestamped and frozen before the market snapshot it is compared with | UTC time | None | 0 comparisons where the prediction is later than the snapshot | PR → MK-05 |
| R-MK-08 | Shall | Two model variants kept apart: one without any market input, one with line movement as a feature | model ID | None | Edge is claimed only from the market-free variant | PR → MK-05 |
| R-MK-09 | Should | Paper staking simulation with at most quarter Kelly and a stake cap | units | Paper only (RG-07) | Drawdown and return reported with intervals | MK-05 → reports |

**Market snapshots: started 18 Oct (approved by Aldemir)**

A snapshot is one game's odds and prices recorded at one moment. Free archives keep mainly the closing line, so first-half lines, props and the movement before tip are lost unless we record them ourselves.

| Snapshot | When | Markets | Source |
| --- | --- | --- | --- |
| Opening | First time a line appears | Moneyline, spread, total | The Odds API, all-games call |
| 24 h before tip | Fixed time | Same, plus first half and player props | The Odds API, per-game call |
| 1 h before tip | Fixed time | Same as 24 h | The Odds API, per-game call |
| Close | About 5 min before tip | Same as 24 h | The Odds API, per-game call |
| Live, MSU games only | Every 2 min (books), every 1 min (Kalshi, Polymarket) | Moneyline, spread, total; exchange prices | The Odds API; Kalshi and Polymarket public data |

**The Odds API budget** ([pricing](https://the-odds-api.com/), [cost rules](https://the-odds-api.com/liveapi/guides/v4/), [markets](https://the-odds-api.com/sports-odds-data/betting-markets.html), checked 18 Oct)

| Plan | Price per month | Credits per month | Fits |
| --- | --- | --- | --- |
| Starter | Free | 500 | No: no historical data, too few credits |
| START 20K | $30 | 20,000 | Ongoing collection (about 6,000 credits a month in season) |
| START 100K | $59 | 100,000 | One month for the backfill (about 36,000 credits), then drop to 20K |
| START 5M | $119 | 5,000,000 | Not needed |

- Cost rules: a live call costs markets × regions; a historical call costs 10 × markets × regions; empty answers are free. Historical game lines go back to June 2020 (5-minute snapshots since September 2022); first-half lines and player props only from 3 May 2023. NCAAB player props are listed; first-half availability depends on the bookmakers and is checked on the first run.
- Monthly estimate in season: all-games call every hour (about 2,200), first half and props for about 80 Big Ten games × 3 snapshots (about 1,700), MSU live every 2 min (about 1,800).
- Backfill estimate: MSU first-half and prop closes since May 2023 (about 15,000) plus closing game lines for every D-I game day since 2020-21 (about 21,000).

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-MK-10 | Shall | Merged into R-MK-02 (18 Oct): Snapshot collection runs from 18 Oct on the schedule above (P0m approved; job B of prompt 002) | snapshots | Plan purchase waits for Aldemir; free sources start first | Weekly coverage ≥ 95% of scheduled games | Approval → MK-02, MK-03 |
| R-MK-11 | Shall | Credit log per call (endpoint, markets, credits used) with a monthly cap; alert at 80% of the plan | credits | None | Log sum equals the API's usage headers | APIs → CS-03 |

**Market collector rows (from inbox 006, Mac session, 18 Oct).** The runner built the collector foundation (no live collection; 105 tests pass) and proposed IDs that collide with R-MK-01..11 above. They are renumbered R-MK-12..33 here; the runner's own ID stays in the last column so its code and test pointers survive. These sit under the existing R-MK rows as their collector-level detail. All sources stay disabled until each decision is recorded.

| ID | Tier | Requirement | Unit | Exceptions | Test | Runner ID |
| --- | --- | --- | --- | --- | --- | --- |
| R-MK-12 | Shall | Collector is read-only by construction: one HTTP client, allowlist of exact host/method/path; GET only (plus listed Polymarket batch reads); no account, order, trading, balance or wallet code. | n/a | CBBD bearer header on the CBBD host only | test\_guard.py | R-MK-01 |
| R-MK-13 | Shall | Every response written raw (gzip, as received) with one manifest line before parsing, recording sha256\_received (before any redaction) and sha256 of the stored body; the raw root is guarded as private. RESOLVED in code 2026-10-18 (raw\_store.py, models.py ManifestEntry.sha256\_received). (rev. 18 Oct) | µs, bytes | Polymarket identity-field redaction, recorded in the manifest | Unit test: redacted body gives two different hashes, both in the manifest; writing raw under the repo raises (passes). | R-MK-02 |
| R-MK-14 | Shall | Prices stored one row per outcome × market × book × snapshot, keyed on the ESPN event ID; spreads and moneylines per team, never home/away. | points, American odds | none | test\_models.py, test\_store.py | R-MK-03 |
| R-MK-15 | Shall | Full two-way or n-way markets carry fair probabilities by power and Shin (multiplicative as baseline), each summing to 1 within 1e-9; one-sided markets store implied probability only. | probability | one-sided markets | test\_devig.py | R-MK-04 |
| R-MK-16 | Shall | Michigan State games: labelled snapshots at T−86,400 s, T−3,600 s and close (T−300 s); a label taken more than 900 s late is not used and is logged as missed; 1-minute prediction-market prices only while the game is in play, from tip to final, with a hard stop at 12,600 s when no source reports the final. The rest of Division I: one pre-game snapshot per game, from at most 3 whole-slate sweeps a day (09:00 US-Eastern, 3,600 s before the first tip, and 600 s before the 1,800 s window that holds the most tips). Every source has a request budget per UTC day and stops for the day when it is used (owner, 4 Dec 2026: minimise traffic, get only what is needed). | s | sources whose history lacks a slot: logged as missing | test\_schedule.py | R-MK-05 |
| R-MK-17 | Shall | Games map to the ESPN event ID by unordered team pair and time window; auto-accept only with one candidate and abs(Δt) ≤ 5,400 s (or same US-Eastern date when a time is missing); else review queue with reason code; unmatched rows kept with flag `unmatched`. | s | none | test\_matching.py | R-MK-06 |
| R-MK-18 | Shall | Team names resolve through a versioned crosswalk to ESPN team IDs; fuzzy fallback never auto-accepts State vs non-State or ambiguous St. names. | n/a | none | test\_matching.py | R-MK-07 |
| R-MK-19 | Shall | A source runs only when enabled in `config/markets.yaml` with its blocking decision recorded; all ship disabled; any paid source needs Aldemir's written approval before its first call. | n/a | none | test\_config.py | R-MK-08 |
| R-MK-20 | Shall | Each run writes a counts-only run record to `results/markets_<date>/` (rows per source, quota seen, contract failures by rule, match-queue size, completeness), never prices. | counts, % | none | test\_run\_record.py | R-MK-09 |
| R-MK-21 | Shall | Every parsed row passes contracts C-01..C-16; a failing row goes to quarantine with its rule ID, never dropped silently. | n/a | none | test\_contracts.py | R-DQ-01 (runner) |
| R-MK-22 | Shall | R-MK-22a: Cross-source line differences > 0.5 points flagged xsrc\_gt\_0p5. (split 18 Oct) | points | none | 100% of seeded > 0.5 differences flagged. | R-DQ-05 (runner) |
| R-MK-22b | Should | Tiered rules XS-1..XS-4 run with thresholds from config until calibrated. (split 18 Oct) |  |  | XS rules run on every pull. |  |
| R-MK-23 | Shall | Credentials come only from environment variables or the keychain, never files in git, and are stripped from every stored URL, manifest line and log. | n/a | none | test\_guard.py, test\_raw\_store.py | R-RG-07 (runner) |
| R-MK-24 | Shall | Raw and parsed market tables stay private (Drive or local, never git, never shared); published outputs carry derived statistics only (CLV, calibration, skill scores). | n/a | none | test\_store.py (path guard) | R-RG-08 (runner) |
| R-MK-25 | Shall | All times stored as UTC with µs precision; US-Eastern used only for date matching and weekly windows via zoneinfo America/New\_York, never fixed offsets. | µs | none | test\_timeutil.py | new-MK-10 |
| R-MK-26 | Shall | The American integer is kept as received; decimal and implied probability are derived from it; exchange rows derive American from probability. | American odds, probability | exchange rows | test\_odds.py | new-MK-11 |
| R-MK-27 | Shall | Rows de-duplicated on (game, source\_event\_id, source, book, market, phase, snapshot label, side, team/player, line, snapshot time); CBBD reported open/close of finished games keyed on the scheduled tip so re-pulls are idempotent; the store skips keys already present in the partition (idempotent across runs). RESOLVED in code 2026-10-18 (models.py dedup\_key, sources/cbbd.py, store.py; tests/markets/test\_engineer\_review\_fixes.py). (rev. 18 Oct) | n/a | none | Two unmatched games with equal totals in one fetch both survive; re-pulling a finished season adds 0 rows; ingesting the same raw twice adds 0 rows (regression tests pass). | new-MK-12 |
| R-MK-28 | Shall | A CBBD spread that is null while the total is present is flagged `possible_pickem`, not read as no line. | n/a | none | test\_parse\_cbbd.py | new-MK-13 |
| R-MK-29 | Shall | Whole-number lines are flagged `line_is_integer`; their fair probability is P(cover given no push). | probability | none | test\_parse\_cbbd.py | new-MK-14 |
| R-MK-30 | Shall | When the booksum is ≤ 1, margin removal falls back to multiplicative and sets `booksum_le_1`; π is always stored. | probability | none | test\_devig.py | new-MK-15 |
| R-MK-31 | Should | schema\_version also written to Parquet key-value metadata; readers refuse unknown major versions. (rev. 18 Oct) | n/a | none | Reader test with a future version fails loudly. | new-MK-16 |
| R-MK-32 | Should | The default fair-probability method is chosen by an NCAAB log-loss and Brier comparison on 2021-22 to 2025-26 moneylines before any result is published. (rev. 18 Oct) | log-loss, Brier | none | Comparison table on file before any result is published; chosen method has the lowest log loss (ties by Brier). | new-MK-17 |
| R-MK-33 | Should | Alert when weekly completeness < 95% two weeks running, an MSU game lacks a close from any enabled source, or a source's unmatched share > 2%. (rev. 18 Oct) | %, count | none | Each of the three conditions raises an alert on a seeded case. | new-MK-18 |
| R-MK-34 | Should | Public ticket and money shares are stored per market snapshot only from a source registered in the source register with terms checked, and only the market-input model variant may read them. (added 18 Oct; was N-MK-01) |  |  | Source register row with terms URL and permission status exists before the first value; 0 values read by the market-free variant (import test). |  |
| R-MK-35 | Shall | The collector runs on the always-on Mac and moves to a small cloud VM if collection uptime falls below 99% over any 2 weeks (D41, 19 Oct). | % uptime | None | Weekly uptime logged; the move follows the rule. | Collector → MK-02 |
| R-MK-36 | Shall | Market sources and what each may do (3 and 4 Dec 2026). CBBD (play-by-play and betting lines): on; the key lives in the macOS keychain, never in a file or the repo; the call allowance is shared, so the collector makes at most 60 calls in December 2026 and stops for the month when the API reports fewer than 150 calls left. Kalshi and Polymarket: public market data only, on the owner's written permission for academic, educational and non-commercial research on publicly displayed data; no account login, no key, no signed request, no order, portfolio or other member route; raw data stays private; low request rate; Polymarket wallet addresses and trader-identifying fields are never stored; the permission text is kept in the private folder. ESPN odds feed: off (D39 of 19 Oct stands: ESPN's terms bar automated collection) unless Aldemir reverses D39 himself. Paid odds history, including The Odds API: no budget; nothing is bought without his written yes. A source whose decision line in config/markets.yaml starts with "pending" or "blocked" is refused whatever the host file says. | n/a | The owner states he holds the Polymarket permission; its text is not yet on file (markets/permissions/polymarket\_2026-12-04.txt). | config/markets.yaml holds each decision with its date; a pending or blocked source is refused (test\_config.py); the calls of the month and the calls left are in the run record; the allowlist holds 0 account, order or wallet routes (test\_guard.py). | R-MK-19, R-MK-12, R-RG-07 |

Answered 19 Oct (D39 no ESPN in the collector; D40 Kalshi and Polymarket disabled until terms are checked; D41 always-on Mac, small cloud VM if uptime falls below 99% over 2 weeks; D42 single 0.5-point rule Shall, XS-1..XS-4 Should); CBBD key stored and verified 18 Oct. Was open (from inbox 006): ESPN option for the collector (schedule only / schedule and odds / none); Kalshi terms; Polymarket terms plus identity stripping; collector host (always-on Mac or small cloud VM); tiered cross-source tolerances vs the single 0.5-point rule. CBBD key: created by Aldemir 18 Oct, storage and test still with the Mac session. Answered 3 and 4 Dec 2026: D40 is superseded for Kalshi and Polymarket (public market data only, on written permission from each; limits in R-MK-36); the ESPN option stays off (D39); a new CBBD key was supplied on 4 Dec and is kept in the keychain; paid odds history: no budget.

## Human-in-the-loop flagging and labeling

The system asks you about the moments it is least sure of, and every answer becomes training data; this is how it improves game by game.

**When it flags**

- Low confidence on a player's identity or a jersey number
- Ball lost, or a scramble (four or more players around a loose ball)
- Player count not 10 for longer than a set time
- Scoreboard reading disagrees with play-by-play
- Set match below a confidence threshold, or a possession that matches no template
- Coverage or matchup unclear after a switch

**What you see for each flag**

- A short clip from a few seconds before to after the moment, with the top-down view beside it
- The model's current guess, prefilled
- One-click confirm, or correct the label

**What happens next**

- Corrections are saved as labels with who, when and which model version
- The model retrains on a schedule, asking first about the cases it is least sure of (active learning)
- A running count of labels per class shows where data is thin

**Label types**

- Boxes, track IDs, jersey numbers, court keypoints, ball position, actions, sets, coverages, possession type

**My part**

- Cut the clips, prefill the guesses, log your corrections, keep the label counts, retrain

**Tools**

- Candidates: CVAT, Label Studio, FiftyOne, Roboflow (license and fit checked in the open-source audit)

**Requirements (testable): human review**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-HR-01 | Shall | Flag triggers (the six above), each threshold in config | rule | None | Seeded test cases raise each flag | All layers → HR-03 |
| R-HR-02 | Shall | Review item: clip with event-type windows from config (shot 3 s before / 2 s after, ball screen 4 / 3, transition from secure catch to first shot, foul 3 / 3, default 3 / 3; reviewer can extend), top-down view beside it, model guess prefilled, one-click confirm or correct. (rev. 18 Oct) | clip; label | None | Config windows used for 100% of items; median time per item <= 20 s (initial value, to calibrate). | HR-01 → labels |
| R-HR-03 | Shall | One labelling and review queue: failed gold cases first, then disagreement (models, sources, invariant breaks) × downstream impact, with a 10% random audit share (R-MM-05) and per-player identity weakness (R-ID-14) as inputs | score | None | Ordering reproducible from logged scores | RR-05 → HR-02 |
| R-HR-04 | Shall | Weekly review budget set in config (default 2 h); the queue never asks for more without saying so | h; items | Aldemir can raise it anytime | Items queued ≤ budget ÷ median item time | Config → HR-03 |
| R-HR-05 | Shall | Each label saved with who, when, model version, tool version | label row | None | 100% of labels carry all four | HR-02 → training, audit |
| R-HR-06 | Shall | Labeller consistency: the larger of 5% of past items and 60 items per guide chapter shown again blind | % agreement | None | Self-agreement ≥ 95% (proposal); lower agreement pauses that label type | HR-02 → gold quality |
| R-HR-07 | Shall | Gold sets built from reviewed items are frozen and never trained on | set version | None | Training manifests contain no gold item IDs | HR-05 → all tests |
| R-HR-08 | Shall | Label counts per class, with thin classes highlighted | count | None | Count view updates after each session | HR-05 → HR-03 |
| R-HR-09 | Shall | Learning curve: model metric after each labelled batch | metric vs labels | None | Curve shown per label type | Retraining → planner |
| R-HR-10 | Should | Second labeller for sets and coverages when one is available | Cohen's kappa | None | agreement ≥ 0.75 (0.80 for labels a gate reads) between the owner and himself on blind re-shows and between the owner and the session's blind labels (proposal; there is one human labeller) | HR-02 → gold quality |
| R-HR-11 | Should | Merged into R-HR-14: Labelling tool chosen (CVAT, Label Studio, FiftyOne or Roboflow) and its license logged | tool | None | Entry in the license register | RG-03 → HR-02 |
| R-HR-13 | Shall | Every JEV consultation is logged privately (question ID, hash of items sent, options shown, answer, exact model version, time), and an automated test proves no pipeline module reads the log. (added 18 Oct; was N-HR-01) |  |  | One row per consultation; import-graph and path-grep test shows 0 references from src/ to the JEV log path. | Lands in: see docs/data/gap\_closures\_round2.md |
| R-HR-15 | Shall | A versioned labelling guide per label type (turnover, screen, identity, events) gives definitions, edge cases and examples before labels count (P0.9). | guide version | None | Every label row cites a guide version. | Labelling → HR-05, VA-01 |
| R-HR-16 | Shall | Labels Claude makes on Aldemir's behalf are stored apart from his own, scored against his labels per type before use, and count as gold only after he confirms them (Aldemir 11 Nov). | label source | None | Every label carries its labeller; agreement per type reported before any AI label is used. | Labelling → HR-12, VA-01 |
| R-HR-17 | Shall | JEV is an outside approver only: it never creates, changes or deletes a label, track, feature or prediction, and its outputs are never features, training labels or win-probability inputs (Aldemir 17 Oct). | rule | None | Import test: no pipeline module reads the JEV log (with R-HR-13). | JEV → audit |
| R-HR-18 | Shall | JEV questions are blind multiple choice (our label, 2-4 close alternatives and "none of these", order shuffled), always with raw broadcast frames, and the JEV model is pinned to an exact version (Aldemir 17 Oct). | rule | None | Every logged consultation has a shuffled option list, raw frames and a pinned version. | JEV → HR-13 |
| R-HR-19 | Shall | Each JEV consultation type is calibrated on Aldemir's locked answer key before its verdicts count and is switched on only at >= 80% top-1 on that key (proposal); confirm at >= 0.85 and dispute at >= 0.70 corrected probability (proposals); recalibrated on every JEV version change (Aldemir 17 Oct). | accuracy; ECE | None | Calibration report per enabled type and version. | JEV → HR-03 |
| R-HR-20 | Shall | A pipeline run with JEV off gives byte-identical outputs to a run with JEV on; JEV cost and tokens are logged per game under a monthly cap set by Aldemir (Aldemir 17 Oct). | bytes; $ | None | Byte comparison passes on a pilot game; cost log present. | JEV → audit |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-HR-12 | Shall | Gold-v1 labelled together: the requirements session pre-labels every item and runs consistency checks (five per team, one ball, numbers that match the roster), Aldemir confirms or corrects every item; only Aldemir's confirmed labels count as gold | label; flag | Items Aldemir skips stay out of gold | 100% of gold items carry Aldemir's confirmation | HR-02 → VA-01 |

## External consultant: JEV

JEV is an outside second opinion, not part of the pipeline: it reads our outputs and the raw frames, writes its verdict to its own log, and nothing in the pipeline ever reads that log.

**Decisions (Aldemir, 17 Oct)**

- Role: third-party approver, authenticator and double verifier only. Never a pipeline module.
- JEV never creates, changes, overwrites or deletes a label, a track, a feature or a prediction.
- Its outputs are never used as model features, training labels or inputs to win probabilities.
- Questions are always asked blind: multiple choice that includes our answer, close alternatives and "none of these". Never "is this X? yes or no".
- Model: the most advanced JEV we can access. Default: TypeSafe API `jev` version that supports images (Jev 1.13 or 1.14 at time of writing), pinned to an exact version, never `jev-latest`. Alternative: open-weights JEV-27B-VL (AutoTrust AI, Apache-2.0) self-hosted on the Colab G4 if API access or rights are a problem. JEV Omni (claims video) only if access is confirmed.

**What JEV is asked (consultation types)**

| ID | Question | Input sent | Answer type |
| --- | --- | --- | --- |
| J1 | Which set is this possession? | \~10 broadcast frames in time order + top-down path drawing + text facts | Choice: our label, 2–4 closest alternatives from the taxonomy, "none of these" |
| J2 | What defense is this, man or which zone? | 3–6 frames across 2–3 s + defender positions as text | Choice: man, 2-3, 3-2, 1-3-1, match-up, press, junk, unclear |
| J3 | Did the defense change scheme in this window? | Frames before and after the detected switch time | Noul (yes probability) + Choice of the new scheme |
| J4 | Which camera shot is this frame? | 1 frame | Choice: main wide, close-up, replay, slow motion, crowd, bench, graphic |
| J5 | Which team or role is this person? | Player crop + reference crops of both kits and a referee | Choice: team A, team B, referee, other |
| J6 | Which referee signal is this? | Referee crop sequence (2–4 frames) | Choice: foul, travel, 3-point attempt, timeout, jump ball, none |
| J7 | Which ball-control state is this moment? | 3 frames around the moment | Choice: MSU ball, Team X ball, contested, in flight, inbound pending, dead |
| J8 | Text classification of availability reports | News/injury text for a player and game date | Choice: available, questionable, out, returned |
| J9 | Text classification of commentary | Transcript lines around a possession | Choice over set and scheme labels, or "not mentioned" |

**Verification packet (what one consultation contains)**

- Frames: up to 10 broadcast frames, oldest first, each with its game-clock time; still JPEG or PNG; each side between 280 and 1568 pixels (resize full frames down, pad or upscale small crops up); rotated upright.
- Optional: the top-down court drawing of tracked paths in the metre grid, clearly labelled "from our tracking".
- Text facts: the measured values (positions in metres, angles in degrees, timings in seconds) and the candidate definitions copied from the taxonomy.
- Example images in the answer options: each Choice option defined by a written definition plus 2–3 example frames from hand-labelled possessions.
- Size: within the API limits (32 MiB per request including all images; each image counted again every time it is referenced). Frames used by several questions go in the state once.
- Every packet stored with an ID, so any verdict can be traced to exactly what JEV saw.

**Independence rules**

- The raw broadcast frames are always included; the tracking drawing alone is never enough, because it comes from our own pipeline and would make JEV agree with our mistakes.
- Our label is never marked as the expected answer; option order is shuffled.
- Example images for the options come from the locked answer key's training split, never from the possession being judged.

**Calibration (before any verdict counts)**

1. Answer key: about 200 possessions hand-labelled by Aldemir, spread across set families, defensive schemes, camera shots and ball states. Locked: never used to train our own models. Split into a part for option examples and a part for calibration.
2. Ask JEV blind on the calibration part; record answer and probability.
3. Group answers by stated probability (for example 0.5–0.6, …, 0.9–1.0) and measure the real accuracy in each group against the key.
4. Fit a correction from stated probability to real accuracy (isotonic regression; Platt scaling if data is thin), separately for each consultation type J1–J9.
5. Report per type: accuracy, calibration error (ECE), reliability curve, and accuracy by our own confidence level.
6. Set verdict thresholds per type from the corrected probability (proposals to tune): **confirms** our label at ≥ 0.85; **disputes** when it picks a different option at ≥ 0.70; anything else is **no opinion**.
7. A consultation type is switched on only if JEV beats a minimum accuracy on the key (proposal: ≥ 80% top-1 on that type). Types below it stay off.
8. Recalibrate whenever the JEV version changes (TypeSafe states accuracy can change between releases).

**What happens with a verdict**

- Confirms: logged; no other effect.
- Disputes: logged and the possession is added to Aldemir's review queue, ranked with the pipeline's own low-confidence flags. Aldemir's decision is the only thing that can change data.
- No opinion: logged only.

**The JEV log (separate store)**

- One row per consultation: packet ID, game ID, possession or frame IDs, consultation type, JEV model and exact version, question text, option list in shown order, JEV raw probabilities, corrected probabilities, verdict, our label and our confidence, latency, cost, timestamp.
- Stored apart from pipeline data, in `MyDrive/MSU-Alpha-3/consultant/jev/` and summarized in reports.

**Audit metrics (reported per game and per season)**

- Agreement rate between JEV and our pipeline, per consultation type and per set family or scheme.
- Dispute rate, and of disputes reviewed by Aldemir, how often JEV was right vs our pipeline.
- Trend over time: agreement should rise as our pipeline improves; a drop flags a regression.

**Budget and scope**

- Consultations at possession level, not per frame: about 70 possessions per game for J1, plus sampled checks for J2–J7 (proposal: 20 per type per game).
- A per-game cost and token log; a monthly spending cap set by Aldemir.
- Every 10th consultation re-run to measure consistency (JEV answers are not fully deterministic).

**Limits to respect**

- Images are still frames only: motion is inferred from frame order, so timing-based actions (slip vs screen, screen angle) carry lower weight; prefer J2, J4, J5, J7 for trust.
- Image support is labelled "dreamer-ready" by TypeSafe: not production grade.
- Broadcast frames sent to a third party: private research use only, logged, nothing sensitive sent.

**Acceptance tests**

- A pipeline run with JEV switched off produces byte-identical pipeline outputs to a run with JEV on.
- No pipeline module imports or reads the JEV log.
- Calibration report exists for each enabled type, with the version it applies to.

**New hypotheses for the registry**

- H24 (JEV-1; first registered as H11, renumbered 18 Oct so JEV comes last): JEV agreement with our pipeline rises as our pipeline's validation accuracy rises (agreement works as a label-free quality signal). Measure: correlation across model versions.
- H25 (JEV-2; first registered as H12): Possessions JEV disputes contain a higher share of our pipeline's real errors than random possessions. Measure: error rate in disputed vs random reviewed possessions.

**License register line**

- JEV (TypeSafe API, pinned version) or JEV-27B-VL (AutoTrust AI, Apache-2.0): external consultant only; broadcast frames sent to a third party for private research; not used for training or features.

**Sources**

- TypeSafe images documentation (attached by Aldemir, 17 Oct): images in state, instructions and criteria; frame-history pattern; limits 280–1568 px, 32 MiB; "dreamer-ready" status; Jev 1.13 and 1.14 accept images.
- [JEV-27B-VL model page](https://www.gradually.ai/en/ai-models/autotrustjev-27b-vl/)
- [JEV Omni summary](https://hermes-ai.net/news/jev-omni-scores-decisions-across-text-images-audio-and-video-in-milliseconds/)
- [Raschka on JEV's Choice, Noul and Score APIs and calibration](https://magazine.sebastianraschka.com/p/classifier-history-and-jev)

## Visualization layer

Every number the system produces can be traced back to the moment of video that produced it.

- Broadcast video and a top-down court replay side by side, in sync
- Movement trails for every player, every pass drawn as an arrow, every switch marked
- Possession value curve across the possession, each action's change marked on it
- Set recognition overlay: the template's path shown faintly beside the players' real paths
- Matchup board: who guarded whom, for how long, with what result
- Heat maps per player, per lineup, per set
- Passing network per game and per season
- Layered win-probability view: game, half, 5-minute windows
- Filters by player, lineup, set, coverage, opponent, game, period
- Export any moment as a clip with its overlays

**Requirements (testable): visualization**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VZ-01 | Shall | Broadcast video and top-down replay side by side, in sync | frames | Non-main-camera frames: top-down shows imputed players greyed | Offset ≤ 1 frame on a whistle check | Tracks → review, pitch |
| R-VZ-02 | Shall | Every number shown links to the frames that produced it | link | None | 20 random numbers clicked through to the right moment | EN-04 → trust |
| R-VZ-03 | Shall | Every number shown with its n and interval; descriptive-only results marked as such | n; interval | None | No number on screen without both | VA rules → all views |
| R-VZ-04 | Shall | Trails, pass arrows, switch marks, value curve per possession with each action's change | overlay | None | Overlays align with tracks within 0.1 m | VL, EV → review |
| R-VZ-05 | Should | Set overlay: the template path shown faintly beside real paths | overlay | Unmatched sets: none | Shown for every matched set | ST-05 → review |
| R-VZ-06 | Should | R-VZ-06a: Matchup board view, with a render test. (split 18 Oct) | views | None | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). | All layers → pitch |
| R-VZ-06b | Should | Heat maps view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06c | Should | Passing network view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06d | Should | Layered win probability with run shading view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06e | Should | Filters view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06f | Should | Clip export view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06g | Should | Foul tracker view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06h | Should | Timeouts left view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06i | Should | Shot chart by sector and ring view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-06j | Should | Lineup plus-minus with n view, with a render test. (split 18 Oct) |  |  | Each view renders from the state tables of a pilot game; every number linked to frames (R-VZ-02). |  |
| R-VZ-07 | Should | One visual standard: metric labels only, one palette, text contrast >= 4.5:1 (WCAG 2.1 AA), layout usable at 375 px width. (rev. 18 Oct) | style guide | None | Style check passes on every view. | Design → P8 |
| R-VZ-08 | Should | Half-time packet: One page per team: score, four factors, runs, foul trouble, bonus and timeouts, set and coverage mix, top 3 possessions by value change with clip references, each number linked to frames. (added 18 Oct; was N-VZ-01) |  |  | Time from first-half video to packet measured and reported on the 3 pilot games (latency is measured, not a gate: K23); 100% of counting stats equal the official half-time box. | Lands in: results/\<game\_id>/halftime\_packet |
| R-VZ-09 | Should | Post-game notes sheet: Ten notes per game, each a one-sentence finding with its number, n, definition and clip reference; ranked by value change and novelty. (added 18 Oct; was N-VZ-02) |  |  | Time from full video to notes measured and reported (K23); passes R-DQ-15. | Lands in: results/\<game\_id>/postgame\_notes |
| R-VZ-10 | Shall | Clip index: Every event, action and possession row carries clip in and out times (video s), a key frame (screen moment, help moment, release), and links to replay segments of the same play (R-VI-20). (added 18 Oct; was N-VZ-03) |  |  | 100% of event rows have clip times; an audit of 100 pulled clips finds the event in ≥ 95%. | Lands in: clip\_index (row\_ref, in\_s, out\_s, key\_frame, replay\_ids) |
| R-VZ-11 | Should | Telestrator freeze-frame: For any possession and moment, a top-down diagram of all 10 players and the ball, with arrows of the next 2 s of movement and labels from the broadcast vocabulary layer. (added 18 Oct; was N-VZ-04) |  |  | Renders from the state tables for any frame of a processed game; positions match the state within 0.1 m. | Lands in: viz template freeze\_frame |

## Compute and storage

Colab works for this if video is processed once into small files and only those are reused; the budget is GPU hours, not raw power.

**Decisions (17 Oct)**

- Quality first: G4 (RTX PRO 6000, 96 GB) is approved when quality needs it
- Budget: 300 compute units now (about 34 G4 hours), plus 100 a month; units expire after 90 days, so they are spent, not saved
- Everything lives in Google Drive: raw video, processed data, labels, models
- Colab is driven from Claude through the Colab MCP server once it is installed

**Colab GPUs and cost per hour** ([McCormick, checked March 2026](https://mccormickml.com/2024/04/23/colab-gpus-features-and-pricing/))

| GPU | Memory | Compute units per hour |
| --- | --- | --- |
| T4 | 15 GB usable | 1.19 |
| L4 | 22.5 GB | 1.71 |
| A100 40GB | 40 GB | 5.40 |
| A100 80GB | 80 GB | 7.52 |
| G4 (RTX PRO 6000) | 96 GB | 8.71 |
| H100 | 80 GB | not yet published |

- No H200 appears on Colab's list.
- Colab Pro has included 100 compute units a month (approximate; confirm in your Colab resources panel). That is about 18 A100-40GB hours, 58 L4 hours or 84 T4 hours a month.
- Idle runtimes still spend units, and the runtime disk is wiped when a session ends ([explainx summary of Colab FAQ](https://explainx.ai/blog/google-ai-pro-colab-a100-h100-200-compute-units-claimed-vs-verified-2026)).

**How to fit the budget**

- Run detection and tracking once per game; save tracks, events and features as small files (tens of MB per game, to be measured on the first game)
- Use L4 or T4 for processing video, A100 only for training
- Process in chunks that can resume after a timeout; save model checkpoints often
- Measure real GPU hours on the first game before planning the season

**Storage**

- One Drive folder for the project:
  - `raw_video/<season>/<date>_<opponent>_<source>.mp4`, never edited or overwritten
  - `registry/` games, rosters, player cards, availability log
  - `processed/<game_id>/<version>/` tracks, events, features as Parquet files
  - `labels/` your review corrections, with who, when and model version
  - `models/<name>/<version>/` checkpoints and their evaluation reports
  - `reports/` per-game and per-season outputs
- Size estimate: about 5.4 GB per 2-hour game at 1080p; 13 games about 70 GB, a recorded season about 190 GB more
- Processed versions are kept side by side, so any result can be rebuilt from the exact inputs

**Other options if Colab is not enough**

- Hourly GPU rental (Lambda, RunPod, vast.ai)
- MSU's high-performance computing center (ICER); access usually needs a faculty sponsor, to be confirmed

**Budget check (arithmetic, to confirm on the first full game)**

- The smoke test measured 0.026 s per frame for detection alone. A 2-hour broadcast at 30 fps is 216,000 frames, about 1.6 L4 hours or 2.7 units for detection; tracking, pose, OCR and calibration come on top.
- In season MSU plays about 8–9 games a month against 100 units a month, so the full pipeline must stay near 10 units per game, including its share of training.
- 300 units buy about 34 G4 hours, 56 A100-40GB hours or 175 L4 hours, and they expire 90 days after purchase.

**Requirements (testable): compute and storage**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CS-01 | Shall | GPU type, GPU-hours and units logged per run | h; units | None | Present in every run record | RR-01 → CS-03 |
| R-CS-02 | Shall | Full-pipeline cost per game measured on the first 3 games; target ≤ 10 units per game (proposal) | units per game | Training runs budgeted separately | Measured value logged; plan revised if over | CS-01 → season plan |
| R-CS-03 | Shall | Monthly plan: units needed vs balance and expiry dates, so units are spent before they expire | units | None | Plan updated monthly; no expired units unplanned | CS-01 → Aldemir |
| R-CS-04 | Shall | Full frame rate on main-wide live play; other shot types get only shot-type classification and OCR at ≤ 5 fps; replay frames get shot-type only. (rev. 18 Oct) | fps | None | Frame-stage mask present for 100% of frames; accuracy loss of any sampling measured before adoption. | VI-03 → DT |
| R-CS-05 | Shall | Storage per game measured (raw GB, processed MB) and Drive use reported monthly against the plan's capacity | GB | None | Report exists monthly | Drive → Aldemir |
| R-CS-06 | Shall | Idle runtimes shut down automatically | min | None | No session idle > 15 min in the unit log (proposal) | Colab → CS-03 |
| R-CS-07 | Shall | Training checkpoints saved to Drive at least every 15 min (rev. 18 Oct) | min | None | Largest gap between consecutive checkpoint timestamps in each training run <= 15 min. | Training → EN-05 |
| R-CS-08 | Should | Fallback compute (hourly rental, MSU ICER) costed when monthly need passes 150% of included units | $; units | None | Costed option on file when triggered | CS-03 → Aldemir |
| R-CS-11 | Shall | Each stage logs throughput (frames/s, GPU-s per 1,000 frames, rows/s) and output size (MB per table per game) into the run record. (added 18 Oct; was N-CS-01) |  |  | Present for every stage of games 1-2; per-game cost model updated from them. | Lands in: run\_records.stage\_metrics |
| R-CS-12 | Shall | Before any reprocessing, compute its cost from the DAG (affected stages × games × measured cost) and require sign-off above 2 compute units. (added 18 Oct; was N-CS-02) |  |  | Cost estimate logged for 100% of re-runs; estimate within ±30% of actual. | Lands in: run\_records.estimated\_units, actual\_units |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-CS-09 | Shall | Storage plan per season from measured sizes: 1.82-1.97 GB per 1080p 29.97 fps condensed replay (2.81-2.92 Mb/s, measured) and processed GB per game per version measured on game 1; Drive use stays under 80% of plan capacity; the 4K estimates move to the plan file. (rev. 18 Oct) | GB | None | Measured size logged for 100% of files; plan updated after game 1; Drive use < 80%. | VI-14 → Drive |
| R-CS-10 | Shall | GPU choice per job by measured throughput: L4 for decoding and inference (hardware video decoder, low unit cost), G4 for training when quality needs it; A100 only if a test shows it is cheaper per processed game | units per game | None | Comparison run on one game recorded before the season plan | CS-02 → CS-03 |

## Validation and evaluation

Every stage is checked against something independent before the next stage is allowed to use its output.

**Against official records**

- Score and clock from the scoreboard reading vs the official play-by-play
- Shot locations from video vs ESPN shot coordinates
- Possession counts vs the box score
- On-court lineups vs play-by-play substitutions

**Vision quality**

- Tracking accuracy (HOTA and ID switches, the standard tracking scores)
- Identity accuracy per player per game on a hand-labeled sample
- Court mapping error in metres
- Set recognition precision and recall against your labels

**Prediction quality**

- Walk-forward testing: train only on games before, predict the next game
- 2025-26 held out until the end
- Calibration: events we call 60% happen about 60% of the time
- Scored with log loss and Brier score, and against the closing line

**Research discipline**

- Hypotheses written down before testing (registry kept in this project)
- Correction for testing many features at once
- Every configuration result reported with its count and uncertainty range
- A small-sample rule: below a minimum count, a result is shown as descriptive only

**Requirements (testable): validation**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-VA-01 | Shall | Gold-v1 as defined under the vision gates; later gold sets versioned the same way | set version | None | Manifest lists every item; frozen hash recorded | HR → every test |
| R-VA-02 | Shall | Court mapping error reported in metres. (rev. 18 Oct) | m | None | 0 reports in other units. | CG-03 → G8 |
| R-VA-03 | Shall | Official-record checks automated: score and clock vs PBP, shot locations vs ESPN, possessions vs box score, lineups vs substitutions | pass/fail | None | Run on every processed game | EN-03 → phase gates |
| R-VA-04 | Shall | Tracking scored with HOTA, IDF1 and ID switches; game state with GS-HOTA | score | None | Reported on gold-v1 every model version | DT → G8 |
| R-VA-05 | Shall | The minimum-count rule uses game-clustered standard errors, and for player-level splits the shrunk posterior's interval; the 1.1 points-per-chance spread is replaced by the value measured on our data after the first 5 games. (rev. 18 Oct) | count | None | reported numbers without n or descriptive flag: 0 | VL-08 → VZ-03, HY |
| R-VA-06 | Shall | Intervals by bootstrap resampling whole games, not possessions, because possessions in one game are correlated | interval | None | Method stated on every interval | All stats → reports |
| R-VA-07 | Shall | Multiple testing: Holm correction within each pre-registered hypothesis family; Benjamini–Hochberg q ≤ 0.10 across exploratory features | adjusted p; q | None | Adjusted values reported next to raw ones | HY, CX-03 → reports |
| R-VA-08 | Shall | Merged into R-HY-05: Null results reported in the same format as positive ones | report row | None | Every registered hypothesis has a result row once tested | HY → reports |
| R-VA-09 | Shall | Regression check: each model version re-runs every gold test of its phase and earlier phases (with tolerance: a drop of more than 1 point (initial value, to calibrate) or below the target blocks the release.) (rev. 18 Oct) | pass/fail | None | 0 releases with a drop above tolerance. | RR-06 → phase gates |
| R-VA-10 | Shall | A timing gold set on the three core games and the source-tier replay (never the hold game): hand-labelled instants, at least 100 (the label sets of config/gold\_v1 give the count per kind) (net frames, whistles, throw-in touches, clock starts, releases) used to measure every latency and alignment error in this review. (added 18 Oct; was N-VA-01) |  |  | 100 labels, each with frame index and labeller; all latency metrics in the run record cite it. | Lands in: review\_labels (label\_kind = timing) |
| R-VA-11 | Shall | A held-out game list per season is registered before any model is fitted: ≥ 20% of games with footage, chosen by game (not possession), stratified by home/away and opponent tier; no hyperparameter, threshold or template is tuned on them; a parameter tuned after its held-out games were read loses its acceptance (R-VA-20). (added 18 Oct; was N-VA-02; 4 Dec) |  |  | Register file with date and hash exists before the first fit; every run record lists whether held-out games were touched (must be "no" except final evaluation). | Lands in: a private register beside the game manifests (the public repo holds only the counts per season and the hash of the register), run\_records.holdout\_touched |
| R-VA-12 | Shall | Temporal leakage test for every model: features for time t use only data with timestamp ≤ t (frames, events, ratings); smoothing filters used as features are causal (no centred windows); a test perturbs all data after t and requires identical predictions at t. (added 18 Oct; was N-VA-03) |  |  | Test passes for 100% of model features; failing features listed in the run record. | Lands in: run\_requirement\_results |
| R-VA-13 | Shall | Reliability per player-level metric: split-half (odd vs even games) correlation across players, and the n (events) at which reliability reaches 0.70; player-level displays hide metrics below that n. (added 18 Oct; was N-VA-04) |  |  | Table with reliability and n70 per metric per season. | Lands in: dq\_reports (metric\_reliability section) |
| R-VA-14 | Shall | Model monitoring: after each new game, calibration (10-bin ECE) and input drift (PSI per feature, R-DQ-08) are recomputed for every deployed model; alert when rolling 10-game ECE > 0.05 or any key feature PSI > 0.25. (added 18 Oct; was N-VA-05) |  |  | Alert log per game; zero silent model updates. | Lands in: run\_records, dq\_reports |
| R-VA-15 | Shall | Broadcast error budget: each derived metric is recomputed on simulated degradations (position noise σ = 0.3, 0.5, 1.0 m; 30 fps; weak-side players dropped as in our coverage maps) using licence-compatible full tracking or our own best frames; metrics that move > 10% at our measured σ are labelled "not estimable from broadcast". (added 18 Oct; was N-VA-06) |  |  | Report with the change (%) per metric per degradation. | Lands in: docs/ report + dq\_reports |
| R-VA-16 | Shall | The gold-v1 game list (3 labelled games and 1 unseen hold game) is registered with game ids and a frozen hash before labelling starts. | list; hash | None | Register file exists with its hash; gate reports cite it. | HR → VA-01, GT-01 |
| R-VA-17 | Shall | Interim truth sets made before gold-v1 (gold v0: 202 turnover items from 11 games, 24 Oct) are registered, frozen, kept private and never trained on. | set version | None | Each interim set has a manifest and hash; training manifests contain none of its items. | Review tool → EV-30, HR-07 |
| R-VA-18 | Shall | Retraining policy: a model is retrained when its drift alert fires (R-VA-14), after a set number of new gold labels, or at a season start; it is promoted only after the regression check (R-VA-09) and can be rolled back to the previous model card. | policy | None | Every model version records its trigger, regression result and previous version. | VA-14, HR-09 → models |
| R-VA-19 | Shall | Two accuracy tiers. Tier 99 (must be right): everything countable or defined by a rule: score, game clock, period, fouls, timeouts, possession, who is on the court, a locked identity, made or missed, shot value. Tier 95 (hard): everything read from pixels with judgement: positions in metres, pose and body measures, action and shot-type labels, defensive coverage. 95% is the floor of tier 95, not the aim, and a row may set a higher target. Every parameter of the metric registry and of every pack names its tier. A parameter that fits neither list is placed by Aldemir before it is built. (Aldemir, 4 Dec 2026) | tier; share | none | Every parameter row and pack metric names a tier (0 without). A tier-99 parameter is accepted only when the lower end of its 95% interval on held-out games is at or above 0.99 (R-VA-20), and it stays there: the same check runs on every new game, and a drop of the lower end below 0.99 reopens the parameter. Development and held-out numbers are printed side by side so a gap (overfitting) shows. | Aldemir 4 Dec 2026 → every acceptance test, R-RR-02 |
| R-VA-20 | Shall | How acceptance is judged. A parameter is accepted only on held-out games, and only when the lower end of the 95% interval of its measured value is at or above its target, with no slack; for a parameter that must never be wrong (for example wrong locked labels) the upper end of the 95% bound on its error rate is under its limit. The interval method is R-VA-06 (whole games resampled, or an exact bound for a share of games): frames, possessions and events inside one game are never counted as independent. Games are split once, by game, into development and held-out sets (R-VA-11); the held-out list is frozen and private. A model, threshold or feature chosen or tuned after looking at held-out games loses its acceptance for that parameter. Tests of whether something matters are written down before the data is looked at (R-HY). Every layer number is measured on real Michigan State video, never on simulation alone. A parameter that cannot reach its target is shown as unknown or with its real interval, never dropped silently; the product is finished when every parameter is either accepted or shown that way. (Aldemir, 4 Dec 2026) | share; interval; count of games | A sample too small to show a pass is stated in the run record: with no failure in n games the lower end of the interval is 0.025^(1/n), so 0.99 needs 368 games, and 13 held-out games give 0.753. | Every run-record row (R-RR-02) holds the development value, the held-out value, the interval, the number of games and the verdict; 0 verdicts of pass with a lower end below the target; 0 parameters accepted on development games alone; 0 parameters still accepted after a held-out read that preceded a change (read log of R-VA-21). | Aldemir 4 Dec 2026 → R-RR-02, phase gates, every pack |
| R-VA-21 | Shall | Gold reads are counted. Gold labels are opened through one scorer entry point and nothing else. Each call appends the run hash, the layer and the date to a private read log, and every scoreboard number prints its read count. Each layer has 3 gold reads per release (initial value, to calibrate). A failed read sends the stage back to the development pool and uses one read; when the budget is spent the layer is reported as failed for that release. The hold game is read once per release candidate. Pass marks of bake-offs are judged on the held-out games of the development pool, never on gold. | reads | none | 0 opens of gold labels outside the entry point (import test); the read count is printed on 100% of scoreboard numbers; no layer has more than 3 reads in a release. | docs/build/ARCHITECTURE.md rule 6 → R-VA-20, R-VA-11 |

## Hypothesis registry (first entries)

Each hypothesis is written before it is tested, with its measure and the minimum count needed; results are reported as found, including nulls.

| ID | Hypothesis | Measure |
| --- | --- | --- |
| H1 | Right-wing ball screen with an above-average shooter in the corner raises MSU points per chance | Points per chance vs same screen without that shooter |
| H2 | A handoff to the right with bigs on both blocks scores differently from other handoff alignments | Points per chance by alignment |
| H3 | After the 2nd offensive rebound in a possession, MSU's scoring chance changes | Points per chance by chance number |
| H4 | The possession after MSU draws a foul scores more than average | Points on the next possession |
| H5 | Fears Jr.'s pass before the assist adds value beyond his assists | Value credited to the hockey-assist pass |
| H6 | Running a set faster than its own average changes its outcome | Points per instance by execution-speed bin |
| H7 | A defense switching from zone to man mid-chance concedes more | Points per chance with vs without a switch |
| H8 | Jersey color matters after controlling for home and away | Margin, with home/away held fixed |
| H9 | Bank shots from specific angle sectors are more accurate than direct shots | Make rate by sector and shot type |
| H10 | Travel distance and time zones crossed lower first-half efficiency | Points per possession, first half |
| H11 | In transition, each extra second before the first shot lowers the value of a numbers advantage, at a measurable rate | Points per possession by advantage state and seconds since change |
| H12 | A catch-to-action latency longer than the player's own median lowers the possession's value | Value change by latency, within player |
| H13 | After about 8 continuous minutes, top speed and decision quality fall | Top speed and decision quality by continuous minutes |
| H14 | Screener–handler timing predicts a pair's lineup margin beyond the two players' separate effects | Pair effect vs timing |
| H15 | The referee crew's foul rate predicts the game total beyond the closing total | Actual minus closing total, by crew foul rate |
| H16 | Our first-half edge is larger than our full-game edge, because first-half lines are less efficient | Closing-line value, first half vs game |
| H17 | After his own turnover, a player's next shot is of lower quality than his baseline | Shot quality after vs not after a turnover |
| H18 | After an 8–0 run, the next possession's value is no different from what the game state predicts (expected null) | Actual minus predicted value after runs |
| H19 | Shooting accuracy differs by basket end and arena (shooting background) beyond chance | 3-point and free-throw % by end and arena |
| H20 | Home crowds shift the foul differential toward the home team | Foul differential by venue type and attendance |
| H21 | At neutral sites, the team whose campus is closer to the venue beats its rating expectation | Margin minus rating-expected margin, by campus-to-venue distance difference |
| H22 | Winning the opening tip is worth about the value of one extra possession and nothing more | Margin by tip result, controlling for ratings |
| H23 | The first possession after a timeout scores more than a matched dead-ball possession without a timeout | Points per possession, after timeout vs matched |
| H24 | JEV agreement with our pipeline rises as our pipeline's validation accuracy rises (agreement works as a label-free quality signal) | Correlation across model versions |
| H25 | Possessions JEV disputes contain a higher share of our pipeline's real errors than random possessions | Error rate in disputed vs random reviewed possessions |

**Numbering rule (Aldemir, 18 Oct): H11 to H23 registered; JEV's hypotheses always come last (now H24, H25) and move up when new ones are added**

| Current ID | Earlier ID | Short name | Stable alias |
| --- | --- | --- | --- |
| H11 | H13 | Transition decay | — |
| H12 | H14 | Decision latency | — |
| H13 | H15 | Fatigue | — |
| H14 | H16 | Pair timing | — |
| H15 | H17 | Referee crew and totals | — |
| H16 | H18 | First-half edge | — |
| H17 | H19 | After a turnover | — |
| H18 | H20 | Runs (expected null) | — |
| H19 | H21 | Shooting background | — |
| H20 | H22 | Crowd and fouls | — |
| H21 | H23 | Neutral-site proximity | — |
| H22 | H24 | Opening tip | — |
| H23 | H25 | After a timeout | — |
| H24 | H11 | JEV agreement as a quality signal | JEV-1 |
| H25 | H12 | JEV disputes find real errors | JEV-2 |

**Traceability: what each hypothesis needs**

"Video" means it cannot be tested from play-by-play alone. Counts are rough estimates for MSU from 13 games and from the full plan of about 105 games (2024-25 to 2026-27); they are replaced by measured counts after the first games.

| ID | Requirements | Data | Video | Rough n: 13 games → 105 games | Main risk and method |
| --- | --- | --- | --- | --- | --- |
| H1 | R-ST-02, R-ST-03, R-CG-05, R-ID-01, R-VL-04, R-VL-08 | Tracks, shooter 3-point history | Yes | \~30 → \~250 screens | Shooter quality vs defense choice; matched comparison on the same screen; needs \~210 per arm (R-VA-05) |
| H2 | R-ST-02, R-ST-03, R-CG-05, R-VL-08 | Tracks | Yes | \~13 → \~70 handoffs (Kohler and Cooper only to 2025-26) | Underpowered: test the role version (two bigs on the blocks), descriptive otherwise |
| H3 | R-MD-04, R-MD-06, R-SY-05, R-SY-06, R-SY-08, R-VL-11 | PBP; video for shot quality | No for the base test | \~20 → \~160 third chances for MSU; millions league-wide | Selection (who rebounds); test league-wide first, MSU as a shrunk deviation |
| H4 | R-RF-03, R-EV-13, R-VL-10, R-SY-06 | PBP | No | \~220 → \~1,800 fouls drawn | Next possession after free throws starts dead-ball; compare shooting vs non-shooting fouls, control game state |
| H5 | R-EV-02, R-EV-03, R-EV-12, R-VL-02 | Tracks, passes | Yes | \~25 → \~200 hockey assists (Fears Jr. confirmed on the 2026-27 roster) | Credit split rule choice; report under two credit rules |
| H6 | R-ST-05, R-ST-07, R-ST-08, R-VL-08 | Set instances | Yes | \~3–5 per family per game | Speed reflects defense; compare within set family, control coverage and shot clock |
| H7 | R-DF-04, R-DF-05, R-VL-08 | Scheme states | Yes | \~15 → \~120 switches | Switches are triggered by actions (selection); compare to chances with the same trigger and no switch |
| H8 | R-CX-07, R-CX-04, R-PR-04 | Registry | No | Home team almost always wears light, so within-venue variation is near zero | Likely untestable on MSU alone; neutral-site games only; registered as low power |
| H9 | R-EV-07, R-CG-05 | Shot labels | Yes | \~25 → \~200 bank attempts | Too few per 15° sector; test 3 wide sectors (0–30°, 30–60°, 60–90°, mirrored) |
| H10 | R-CX-05, R-SY-06, R-PL-03 | Schedule, PBP | No | \~6 → \~50 MSU road games; thousands league-wide | MSU alone is underpowered; test D-I wide with team effects, then MSU |
| H11 | R-TR-01, R-TR-03, R-TR-26, R-TR-08, R-DT-07 | Tracks | Yes | \~100 → \~800 transition possessions | Off-screen error inflates advantage labels; use only labels not marked uncertain |
| H12 | R-CO-01, R-VL-05, R-CO-06 | Tracks, ball | Yes | \~300 catches per game | 33 ms frame resolution at 30 fps; within-player design |
| H13 | R-PL-03, R-CO-07, R-PL-05 | Tracks, lineups | Yes | All rotation players | Coverage bias (R-PL-05); substitution is chosen by the coach |
| H14 | R-CH-01, R-CH-03, R-CH-04 | Tracks, PBP | Yes | Pairs with ≥ 10 min together | Collinearity of pairs; regularised model |
| H15 | R-RF-06, R-MK-01, R-MK-07 | PBP, closing totals | No | All D-I games with known crews | Market may already price crews; market-free variant only (R-MK-08) |
| H16 | R-MK-02, R-MK-06, R-PR-02 | Collected first-half lines | No | Only from collection start (P0m) | Needs ≥ 200 priced games (R-PR-08) |
| H17 | R-CO-05, R-VL-04 | Tracks, events | Yes | \~10 turnovers per game | Within-player; control for shot clock and opponent |
| H18 | R-CH-08, R-VL-01 | Value model | Yes for value; PBP version possible | \~5 runs per game | Regression to the mean; compare with state-predicted value |
| H19 | R-CX-12, R-EV-07 | ESPN shot data, arena registry | No for the base test | Thousands of shots league-wide | Basket end switches at half; control shooter and distance |
| H20 | R-CX-04, R-RF-03, R-RF-06 | PBP, attendance | No | All D-I games | Home teams are often better; control ratings |
| H21 | R-CX-05, R-CX-14, R-FD-06 | Schedule, campus and venue coordinates, ratings | No | All D-I neutral-site games over 10+ seasons (thousands) | Closer teams are often higher seeds placed near home; control ratings and seed |
| H22 | R-EV-14, R-FD-06 | PBP jump-ball records | No | Every D-I game | Effect is tiny (the tip loser gets the next arrow); needs league-wide n |
| H23 | R-EV-11, R-EV-15, R-CH-06 | PBP; video for the set called | No for the base test | \~5 timeouts per team per game; league-wide n large | Timeouts follow opponent runs (regression to the mean); match on score run and clock |
| H24 (JEV-1) | External consultant: JEV; R-RR-01, R-VA-09 | JEV log, gold-set scores per model version | Yes | One point per model version | Few versions early; report as a trend, not a test, until ≥ 8 versions (proposal) |
| H25 (JEV-2) | External consultant: JEV; R-HR-02, R-HR-05 | JEV log, Aldemir's reviews | Yes | \~20 disputes per game reviewed vs a random sample of equal size | Reviewer must not see whether an item came from a dispute or the random sample |

**Requirements (testable): hypothesis protocol**

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-HY-01 | Shall | Every hypothesis registered before its data is looked at, with: statement, expected direction, primary metric, smallest effect that matters, requirement IDs, analysis method, confounders and controls, decision rule, date | registry row | None | `config/hypotheses.yaml` has every field for every ID | Aldemir, planner → VA |
| R-HY-02 | Shall | Sample size set by Aldemir for each hypothesis and recorded before testing; achieved power reported after | n; power | None | Both values present on every tested row | Aldemir → HY-05 |
| R-HY-03 | Shall | A tested hypothesis is never edited; a changed version gets a new ID (H3 → H3a) | ID | None | Registry history shows no edits after the test date | Registry → audit |
| R-HY-04 | Shall | Exploratory findings marked exploratory and promoted only after confirmation on held-out games | label | None | No exploratory result appears in reports without the label | VA-07 → reports |
| R-HY-05 | Shall | Result row per test: estimate, interval, adjusted p, n, data version, decision; null results in the same format as positive ones (from R-VA-08) | row | None | Present for every tested hypothesis, nulls included | Tests → reports |
| R-HY-06 | Should | Replication across seasons and on Big Ten data once available | estimate per season | None | Replication row added when data allows | HY-05 → reports |
| R-HY-08 | Shall | Any claim that a reaction (timeout, scheme change, substitution, press) changed outcomes uses a registered identification design: natural experiment (media timeouts set by the clock, as in beliefs B1), matching on score, time, run size and lineups, or a regression-discontinuity on rule thresholds (bonus at the 7th foul); pre/post comparisons are never reported as effects; sensitivity to unmeasured confounding stated (Γ). (added 18 Oct; was N-HY-01) |  |  | Hypothesis row names the design and Γ; reviewer check fails rows without them. | Lands in: hypothesis\_results.design, hypothesis\_results.gamma |

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-HY-07 | Shall | JEV hypotheses are always numbered last; when a new hypothesis is added they move up by one. Each keeps a stable alias (JEV-1, JEV-2 …) and every ID change is logged in the mapping table, so logs stay linked | ID; alias | None | Registry order check: no non-JEV ID above a JEV ID; mapping table covers every change | Aldemir, 18 Oct → registry |
| R-MR-01 | Shall | config/metrics.yaml is the metric registry: every metric has an id, definition, formula, unit, value range, data tier, depth and computability, and every published number cites a metric id (the tab "Stat catalogue (18 Oct)" holds further proposals new-MR-01..06). | registry row | None | 100% of numbers in views and reports resolve to a registry id; the registry passes its schema check. | Stat catalogue → EN-18, PR-14 |
| R-MR-02 | Shall | Every metric with computable\_now in {yes, after\_pbp, after\_tracking} has a unit test of its formula on a fixture before its first use in a result (from new-MR-02). | unit test | None | One test per id on hand-computed fixtures (first two MSU games plus synthetic edge cases: overtime, zero denominators, missing rows); counts and ratios exact, floats within 1e-9; coverage = 100% of `yes` metrics before the first release, and 100% of each later tier before that tier ships. | MR-01 → results |
| R-MR-03 | Shall | Every metric used as a pre-game or in-game feature obeys its `as_of_rule` (no data after the cutoff) (from new-MR-03). | leakage test | None | Leakage test: replacing all rows stamped after the cutoff (tip for pre-game, the frame time for in-game) with random values changes 0 feature values (tolerance 0) across all registered features on the fixture games; external rating features use only snapshots dated before tip. | MR-01 → features |
| R-MR-04 | Shall | Every threshold, window, weight or constant inside a registered formula is a parameter of that metric and an R-CX-29 registry entry (from new-MR-04). | parameter | None | A linter finds 0 numeric literals in metric code other than unit conversions and registry lookups; 100% of `parameters` keys exist in the R-CX-29 registry; `parameter_index` has 0 keys with conflicting defaults or units. | MR-01 → CX-29 |
| R-MR-05 | Should | Registry inputs resolve to the schema and units follow the project unit list (from new-MR-05). | input map | None | 100% of `table.column` inputs resolve to `schema/tables` once the proposed columns are adopted (now 99.8%); 0 units in feet, inches or mph; every percent unit on 0-100 and every probability on 0-1. | MR-01 → schema |
| R-MR-06 | Should | Registry change control: ids are never reused or renumbered; a retired id points to its successor; every change bumps `version` and is logged in `registry_change_log` (from new-MR-06). | change log | None | Diff check between versions: 0 reused ids, 0 dangling references, 100% of changes logged with date and reason. | MR-01 → registry |
| R-FP-01 | Should | Movement fingerprint (goal 9; active since the freeze was lifted on 3 Dec 2026; stream D): one instance of one action by one player (jump shot, free throw, closeout, drive, screen set, box-out, pass, defensive slide) is cut from the tracks by the movement grammar. Pose features are measured in body units (stature or torso lengths, not pixels) at named moments (set, dip, release, landing) and as timings between them, for each locked player, against a reference group: teammates, a position, the league sample we hold, or the player's own earlier games. | features | Games below 1080p60 (R-ID-18): none | Heat map, explanation and outcome link as in R-FP-02, R-FP-03 and R-FP-07; first action: the jump shot (milestone M6). | Identity, pose, grammar → FP-02 |
| R-FP-02 | Should | Each feature is compared with position-matched peers from the same broadcasts by robust z-score (median and MAD), and with the player's own earlier games. | z-score | None | Heat map of players by features for one action: each cell is the distance from the reference in standard deviations, with the number of instances behind it; a cell with too few instances or a feature that fails the repeatability gate (R-FP-07) is shown as unknown, never as a colour. | FP-01 → FP-03 |
| R-FP-03 | Should | Explanations of outliers are written only from the numeric feature table. | text | None | Every sentence cites a feature value. | FP-02 → views |
| R-FP-04 | Should | A new action type joins only after its features reach reliability ICC >= 0.6 (first pilot proposal: catch-and-shoot). | ICC | None | Reliability report per action type. | FP-02 → FP-01 |
| R-FP-05 | Should | Guardrails: no face data, no race or ethnicity proxies (body measures only normalise), no health or injury inference. | rule | None | Feature inventory audit. | RG → FP rows |
| R-FP-06 | Should | Individual fingerprint outputs stay private. | access class | None | Access audit. | FP-03 → RG-13 |
| R-FP-07 | Should | Measurement lab. A body or motion parameter enters the product only through five gates: (1) a definition in metres, seconds or degrees, with the frames it can be read from; (2) a resolution budget: pixels per centimetre at the distances we see, the error of one reading, and how many independent readings bring the error under the size of the effect looked for (frames within about 0.5 s count as one reading); (3) repeatability: the same player measured in different games agrees within the stated error, and a measure that fails is not used, whatever it seems to show; (4) the privacy check: body geometry, kit, shoes and motion only, no face data and no skin, hair, race or health cue; (5) a test of whether it relates to anything, written down before the data is looked at (config/hypotheses.yaml). Floor distances and heights are divided by the player's listed height; times are in seconds between key moments; without a court scale the unit is torso length (neck point to mid-hip). The silhouette top and the head-top point are never a unit or a feature. Outputs describe mechanics, never the person's health. The repeatability threshold is the one of R-FP-04. | m; s; degrees; stature; torso lengths | Verdicts per measure are in MEASUREMENT\_LAB.md section 4: from wide shots at 720p, shoe size and standing reach are not feasible and wingspan is a coarse class only; stride, jump height and hand position at the catch are feasible. | Each measure shown on a player page has a gate record (definition, budget, repeatability result with interval, privacy check, hypothesis id); 0 measures shown without it; a measure that fails the repeatability gate is shown as unknown. | docs/build/MEASUREMENT\_LAB.md → R-FP-01, R-FP-04, R-PC-05 |

## Open questions and decisions

These need your answer before the requirements are ranked.

- [x] Sample size: start with the free games; you record every 2026-27 game on B1G+, and add older games back to 2024 when the core roster was together
- [x] "Low ball" is low post
- [x] Availability log: you fill or confirm statuses; I search news for each game date
- [x] Nano Banana images: tested later, not now
- [x] MSU pitch: after the first 13 games are processed
- [x] Storage: everything in Google Drive; compute: G4 approved when quality needs it
- [x] Confirm the first 13 games (confirmed 18 Oct, 22:39 ET): 2026 tournament (North Dakota State, Louisville, UConn), 2025 tournament (Bryant, New Mexico, Ole Miss, Auburn), 2025-26 regular season (Illinois, Duke, Kentucky), then 2024 games to fill the rest
- [ ] B1G+ recording quality: resolution and frame rate on your first recording
- [ ] Historical betting lines: plan set (see the odds section); first job is pulling closing lines for every MSU game since 2021-22
- [ ] Set-template sources: FastModel PlayBank first; about 20 MSU sets documented, to be confirmed against film
- [ ] First templates: generic sets or MSU's own plays you know (comment thread on the set list). Licenses decided: any dataset or open-source part we can lawfully access may be used for this research; every component's license is logged so non-commercial terms are known if the project ever goes commercial.

**New questions from the requirements pass (18 Oct)**

- [x] Gate 8 = court mapping and game-state tracking: approve?
- [x] Reword "Court mapping error in feet" to metres in the validation list (R-VA-02): yes?
- [x] Answered 18 Oct: both approved; the old line now says metres and gate 8 is named. Jersey colour and home court cannot be separated at true home games; neutral-site distance is added instead (R-CX-14, H21). The paid source is The Odds API historical data. Sample sizes per hypothesis are set by Aldemir (R-HY-02).
- [x] Register H13 to H25 (renumbered 18 Oct because JEV's hypotheses took H11 and H12)?
- [x] Start market snapshots (P0m) before the first 2026-27 game, despite the build freeze, and which paid source (The Odds API, about $59–$119 a month)?
- [ ] Play-by-play-only track for all D-I games (P0p) in scope, so H3, H4, H10, H17, H21, H22, H23, H24 and H25 get league-wide samples?
- [ ] H8 (jersey colour): keep as a low-power test, or descriptive only?
- [x] Is Jeremy Fears Jr. on the 2026-27 roster (H5)?
- [x] Which 3 games make gold-v1, and which one is the unseen hold game?
- [ ] Who labels gold-v1, and is there a second labeller for kappa (R-HR-10)?
- [ ] Per-game compute target of 10 units (R-CS-02): OK?
- [x] Transition thresholds (primary by 7 s, early 7–14 s): match your coaching definition?
- [ ] Speed bands for load (2.0, 4.0, 5.5 m/s): keep, or use yours?
- [x] Record opponents' other games on B1G+ too, for R-OS-03?
- [x] Review budget default of 2 h a week (R-HR-04): OK?
- [x] Phase tags on each row: now, or after sign-off?

**Answers from Aldemir, 18 Oct 22:39 ET**

- [x] Hypotheses registered (H11–H23); JEV's always come last (H24 = JEV-1, H25 = JEV-2), per R-HY-07.
- [x] Market snapshots: start now (R-MK-10); exception recorded in `coord/PROTOCOL.md`.
- [x] Jeremy Fears Jr. is on the 2026-27 roster.
- [x] First test cases (not gold-v1): MSU's last three 2026 NCAA tournament games. Requirements work continues first.
- [x] Transition: defined by game state, as Aldemir described (R-TR-08 to R-TR-10).
- [x] Opponents' other games are not recorded; their depth comes from data sources (R-OS-05).
- [x] Review budget 2 h a week: OK. First 13 games: confirmed. Every available game downloaded at the best quality (R-VI-14).
- [x] Phase tags: added after sign-off (decided by the requirements session).
- [x] Hometown region, distance from campus, high school and AAU program: kept as written (R-PC-02, R-PC-03).

**Still open**

- [ ] Odds API plan: one month of START 100K ($59) for the backfill, then START 20K ($30) a month?
- [x] Play-by-play-only track: approve? (Every D-I game's play-by-play text, no video, about 5,500 games a season; gives league-wide samples and the opponent depth we no longer get from video.)
- [ ] Jersey colour (H8): descriptive only, tested only at neutral sites and alternate-uniform games?
- [x] Gold-v1: you label it yourself (system pre-fills, you correct), or is there a second person?
- [x] Speed bands (walk < 2.0, jog 2.0–4.0, run 4.0–5.5, sprint > 5.5 m/s): keep as a start and recalibrate on our data?
- [x] Compute target of about 10 Colab units per game (100 units a month ÷ about 9 games a month): OK as a ceiling?

**Answers from Aldemir, 18 Oct 22:51 ET**

- [x] Play-by-play track approved, with two jobs: more data on opponents, and an independent check of our computer vision (R-SY-06, R-SY-10, R-TR-17).
- [x] 10 units per game is fine; more is allowed when spare units would otherwise expire.
- [x] Gold-v1 is labelled by Aldemir and the requirements session together: the session pre-labels and checks consistency, Aldemir confirms or corrects every item (R-HR-12).
- [x] Speed bands: the baseline stays; research added (job E of the prompt).
- [x] Transition: broaden to the whole transition game (research added; R-TR-11 to R-TR-17, job D of the prompt).
- [x] Odds API plan: later. Market collection continues with free sources only (CBBD, ESPN, Kalshi, Polymarket); The Odds API waits for Aldemir's yes.
- [ ] Jersey colour (H8): still open.

* [ ] Paid data, when you are ready: KenPom API ($145/yr, the only KenPom channel that allows model building) and EvanMiya Basic ($30/yr)? (R-DS-07)
* [x] (D10, 19 Oct: hoopR ESPN-based files are reference only until ESPN terms are checked) ESPN's terms forbid automated collection: OK to take ESPN-derived data only through hoopR's prebuilt releases and use CBBD as the main play-by-play source? (R-DS-02, R-DS-06)

**Inboxes 002–005 (18 Oct): defaults the requirements session took (override any)**

The four research inboxes asked about 100 questions; most are settled by one rule: store every variant side by side and pick one reporting default.

- Screens: both rules stored, strict for reports (R-ST-17). Defense set: our rule and a CTG-like rule both stored. Get-back clocks: all three kept (R-DF-20).
- Transition: every outside definition stored (R-TR-18); our state rule is primary; play-by-play comparisons use the ball-through-the-net anchor (R-TR-21); numbers margin 1.0 m by default (R-TR-22); end-of-period possessions excluded from push rates (R-TR-23); run-out is a coach tag only.
- Possession unit: our possession with chances inside it (KenPom-style), with chance-level columns for Synergy-style comparisons.
- Speed bands: one project set, 2.0 / 4.0 / 5.0 / 5.83 m/s (R-PL-11), also used for cut speeds; accelerations reported only if the gates pass, even if that means none (R-PL-12). Pelvis on the floor is the tracked point. Minutes played is the load denominator.
- Rim centre: 1.6002 m from the baseline (4 ft to the backboard + 6 in to the ring + 9 in ring radius = 63 in); the 1.575 m in the offense file is treated as an error, confirmed in P0.1.
- Vocabulary: one canonical spot table with named variants; short corner as defined in config/named\_spots.yaml (3.5 < |x| < 6.6008 m, y < 1.5 m); collisions namespaced (R-ST-22); `motion_starts.md` holds canonical templates (R-ST-21).
- Women's, high-school, NBA and European items: low-weight priors only, never templates for MSU.
- Market hypotheses: pooled D-I with MSU as a subgroup. H10: two-sided, home and away separately (pending your yes in the candidates tab).
- Hypothesis candidates: 82 candidates in Hypothesis candidates, numbered C1–C82, with a suggested first batch.

**Questions only you can answer**

- [ ] Which hypothesis candidates to register first (suggested: batch 1, the play-by-play and market ones)?
- [ ] MSU's in-house set names, and what "2le", "Trade", "naked curl", "L option" and "EOQ" mean; which older sets are still run; MSU's current ball-screen coverage, press break and break roles (trailer, leak-out)?
- [ ] Any access to a wide (all-court) camera angle, or to wearable or radar data (e.g. MSU's Catapult), even for a few practice segments, to check our speed and acceleration?
- [ ] The ESPN-derived play-by-play files and parser (made before the terms note, in a temporary folder on your Mac outside the project): keep as provisional, copy into the repo, or let them go and rebuild from CBBD and hoopR?
- [ ] Create the free CollegeBasketballData.com API key (needs your account).
- [ ] Download the 2025-26 NCAA men's rulebook PDF (too large for the research tools) so rule numbers, the baseline-run rule and any 2026-27 shot-clock changes can be confirmed in P0.1.
- [ ] May research sessions read sites that block bots (MGoBlog, Breakthrough, The Only Colors) through the built-in browser, as one already did?

**Answers from Aldemir, 18 Oct 09:18 ET**

- [x] MSU in-house set names and terms: not known; templates stay generic until film confirms them.
- [x] No wide camera angle and no wearable or radar data: speed and acceleration checks rely on hand-timed runs and frame counts only (R-PL-13); the external anchor step is dropped.
- [x] ESPN-derived files: keep, quarantined as reference only (R-DS-10); the Mac session copies them out of the temporary folder.
- [x] CBBD key created (R-DS-13). Rulebook: downloaded from ncaa.org into `docs/rules/` (2026-27 rules book, case book, 2025-26 and 2026-27 changes); the court constants match, and the shot-clock reset rule was corrected (R-MD-06).
- [x] Chrome access for bot-blocking sites: approved, read-only (R-DS-15).
- [x] Written permission requests to Sports-Reference and Massey: yes; drafts sent to Aldemir (R-DS-12).
- [x] KenPom: the connected tool is a Parse.bot scraper with about 100 calls a day, not the official API (R-DS-14).

Superseded later the same day (coord/BOARD.md, 18 Oct 13:45Z: no Parse.bot KenPom scraper for project data; ESPN files reference only, never model input) and by D10 and D12 (19 Oct). **Data decisions by Aldemir, 18 Oct 09:29 ET (logged per R-DS-02; they override R-DS-10 and R-DS-14 for now)**

- [x] Free sources first; paid only if the free set proves useful, then contact MSU basketball staff.
- [x] CollegeBasketballData.com is used (free key, 1,000 requests a month).
- [x] The ESPN data already pulled is kept and used as a working source, not only as a reference.
- [x] KenPom through the connected free tool (about 100 calls a day) is used for now.
- [x] Known risk accepted by Aldemir: ESPN's and KenPom's site terms restrict automated collection and ML use; every table from these two sources carries a source tag so it can be swapped for CBBD, hoopR or the official KenPom API later without rework, and none of it goes into the public repo (R-RG-11).

**Decisions by Aldemir, 18 Oct 09:52 ET**

- [x] No fixed timeline: games missed while building become validation games.
- [x] Data dictionary split into workflows for Claude Code: players (W1), games and stats (W2); prompt `coord/prompts/003-data-dictionary-and-first-games.md`.
- [x] Download the latest MSU full games from YouTube at 1080p60 as the first test cases (W3, freeze exception recorded in `coord/PROTOCOL.md`).
- [x] The MSU pitch needs a result, not a demo: an alpha.

| ID | Tier | Product | Unit | Exceptions | Test | Source → feeds |
| --- | --- | --- | --- | --- | --- | --- |
| R-PT-01 | Shall | Pitch package: walk-forward results of engine levels L1-L3 against closing lines (CLV, log loss, intervals, n), plus one fully processed MSU game showing what video adds, including its half-time packet and post-game notes (R-VZ-08, R-VZ-09), every number linked to frames and reconciling with the official box. (rev. 18 Oct) | report; video | No edge claim below the R-PR-08 sample rule; results shown as they are, nulls included | Sign-off on file; 100% of counting stats equal the official box. | PE, MK, VZ → P8 |

Improvement pass of 18 Oct: see the tab Improvement pass — 18 Oct (inbox 008) (folded into this tab on 18 Oct; see the next line).

18 Oct: improvement pass folded in (210 rows revised, 202 added); originals in the Superseded tab Superseded texts (18 Oct).

Stat catalogue (1,571 metrics, proposed): see the tab Stat catalogue (18 Oct).

Validation of the 18–20 Oct decisions (four research reviews, proposals awaiting Aldemir): Validation — 20 Oct
