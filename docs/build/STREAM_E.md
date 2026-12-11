# Stream E: the play-by-play product (build plan)

Version 0.1, 4 Dec 2026. Read `docs/build/MISSION.md` first. Stream E builds what needs no video: the state fold,
the lake and its query layer, the metrics, win probability and the post-game report. Vision plugs into it later.

Contracts: `config/data_platform.yaml` 0.1.1, `state_machine.yaml`, `live_state/`, `metrics.yaml` 0.7.0,
`invariants.yaml`, `views/` 0.1.1, `gold_v1/`, `schema/tables/`. On a disagreement the pack changes first.

## 1. State of the slices

| Slice | What | State | Exit test in one line |
|---|---|---|---|
| plan | This page, the environment, the split by game | done 4 Dec 2026 | Split frozen; 347 existing tests pass |
| E1 | Production state fold and game gate | built 4 Dec 2026; waits for the independent check | Met: 8,063 of 8,063 held games equal the reference, 0 cells differ, in the file's row order and in the canonical order (period, clock, play id) that production stores (`results/product/E1.json`). Open on the 8,026 games not yet assigned: 2 fail the machine gate (play type `Shot`, untyped), 39 break kinds have no class in the pack |
| E2 | Lake, run records, lineage, query layer | after E1 | Platform rows hold; a second run writes 0 files |
| E3 | Metrics bound by registry id | built 4 Dec 2026; waits for the independent check | Met on the first 37 games (`results/product/E3.json`, `metrics.json`): 329 of 329 entries in one class, each unserved one with its missing table or source; 156 served by id (pass mark 145; 69 in full, 87 in part); 0 differences from the second computation (107,104 rows on 23 development games, 61,409 on 13 held-out games); counting stats of the official box equal in 8,074 and 4,058 rows; held-out games read once (13 of 13 fully equal, exact 95 % interval 75.3 % to 100 %); 0 of 2,376 private L4 values without a partner. Open: the 8,026 later games are not assigned to a set, so they were not read; 167 entries wait on a table, 6 on a source |
| E4 | In-game win probability and market comparison | built 4 Dec 2026; waits for the independent check | Met (`results/product/E4.json`): model `wp1-6b5eaabe113d` (family WP-1, 4 features) fitted on 5,298 development games, scored once on 2,650 held-out games. PM-1 met: Brier of WP-1 minus B1 is -0.0066 (upper end -0.0052); on the 2,340 games with a line -0.0026 (upper end -0.0016). PM-2 met: ECE 0.012 (upper end 0.020, limit 0.03); last 240 s 0.010 (upper end 0.020, limit 0.05). PM-3 met as a bound: 0 swings in 2,650 games (at most 0.11 % of games at 95 %); development games show 5 in 5,298. Market: 2,340 priced games, no edge claim (the model reads the closing line; exchange prices are not matched to games). Open: the forward cut to 2026-27 alone is short of games (468 with a line, about 620 needed); the 8,026 later games were assigned to the sets in this slice (5,298 development, 2,650 held out, 115 excluded) |
| E5 | Post-game report, one HTML file per game | after E4 | 37 pages; view rules hold; synthetic copy public |

One slice at a time: build, independent check on another model, commit by the lead. Each slice updates this
table, so a stopped job resumes from the repo and from `~/MSU-Alpha-3-private/work/stream_e/<label>/`.

## 2. Environment

- `~/MSU-Alpha-3-private/venv-product`, made with uv on Python 3.12.1: pyyaml 6.0.4, pyarrow 26.0.1, duckdb 2.0.1,
  numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, pytest 9.2.0 (324 MB). scikit-learn is not installed.
- `pyproject.toml` has the group `product` under optional dependencies. `uv.lock` was not touched: the
  prototypes hash it into their code version, and it is not a path of this stream. The lead locks it.
- Run: `OMP_NUM_THREADS=1 PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python ...`. At most 2 worker
  processes, one run at a time. Free disk is about 12 GB; the lake of 37 games is about 35 MB.
- Checked on 4 Dec: the package imports; `tests/state` and `tests/platform` pass with the test Python and with
  the product Python (347 each); DuckDB answers a query.
- Tests use made-up games; tests that read private data are skipped without it. `src/` never imports from
  `tools/`: a test in `tests/state_prod/` checks it.

## 3. How a number is accepted (the 95 % rule of this stream)

- The sampling unit is the game. A statistic is computed per game first, then summarised over games.
- A mean over games gets a t interval and a game bootstrap (10,000 resamples, seed 20261203), both printed.
  A share of games gets the exact (Clopper-Pearson) interval. A proportion inside a game gets Wilson.
- A "never wrong" number with 0 failures in n games has an upper 95 % bound of 1 - 0.05^(1/n) on its failure
  rate per game: 20.6 % at n = 13, 8.0 % at n = 36, 5 % at n = 59, 1 % at n = 299.
- Games needed for a mean: n = (1.96 s / d)^2, with s the spread between games and d the distance from the
  estimate to the limit. Every report prints this n beside a number that is not accepted.
- A number is accepted only on held-out games, and only when the bad end of its interval meets the target.
  Otherwise it is shown as unknown, or with its real interval and the words "not accepted". Never dropped.
- Equality with a reference (the oracle fold, the official box) is a census on all games. It proves "same as
  the reference" and nothing about unseen games.
- **Seen before the split.** The typing rules, the gate caps and the 70 prototype bindings were made while looking
  at all 37 games. For those no held game is unseen: their held-out evidence starts with games stored after
  4 Dec 2026. Every parameter carries this flag in its report.
- Every run record states `holdout_touched` (R-VA-11). Held-out games are read to score, never to choose. A
  choice made after a held-out score costs the parameter its acceptance until new held-out games exist.

## 4. The split by game (rule E-SPLIT-1, frozen 4 Dec 2026)

Code: `src/msu_alpha/lake/split.py` (the rule), `tools/product/split_games.py` (`--draw` once, then `--check`
and `--add`), `tests/lake/test_split.py`. Private list: `~/MSU-Alpha-3-private/product/holdout_games.json`
(read-only). Public record: `results/product/split.json` (counts, strata, seed, SHA-256; no game id or code).
The table is the draw of 05:02 UTC on the 37 games held then ("the first 37" on this page).

| Stratum (season, site) | Games | Development | Held out | Of them in the gold register |
|---|---|---|---|---|
| 2025-26 home | 17 | 11 | 6 | 2 |
| 2025-26 away | 10 | 7 | 3 | 2 |
| 2025-26 neutral | 7 | 4 | 3 | 3 |
| 2026-27 home | 2 | 1 | 1 | 1 |
| **All** | **36** | **23** | **13 (36.1 %)** | **8** |

One more game is listed as excluded: the game gate says `broken_attribution`. It is in neither set.

The rule:

1. A game that fails the game gate is in neither set. It may enter when a later version of it passes.
2. Stratum = season and site of the focus programme (home, away, neutral; `other` when it does not play).
3. Decision D19 comes first: the eight games of the gold-v1 register (core, hold, extra, source tier) are held
   out here too. Nothing is tuned on a registered game, so this split and `config/gold_v1` agree.
4. Inside a stratum the registered games come first, then the rest in the order of
   sha256(seed | salt | source | game id). Seed 20261203 is public. The salt is private, so the repo cannot
   rebuild the list. The k-th game is held out when it is registered, or when the stratum holds fewer held-out
   games than round(k / 3).
5. The rule reads the key, the season, the site, the gate status and the gold flag of a game. It reads no score,
   no play and no model output. The draw was made before any model or threshold of this stream existed.
6. **New games.** A game is assigned by the same function when it is first stored, as the next game of its
   stratum (`split_games.py --add --batch <date>`). A stored assignment never changes; a new game only adds a
   row and a new public hash. A game is never assigned after a model has seen its result. A game the register
   does not hold (`set_of` gives None) is read by no fit, no threshold choice and no debugging: the caller refuses.
7. Per season the held-out share is 35.3 % (2025-26) and 50 % (2026-27); D19 asks at least 20 %. Opponent tier
   (named by D19) is not a stratum: with 36 games the cells would be empty. It is reported once ratings are stored.

**The pull of 4 Dec.** After the draw, stream A stored 531 more games (lead note at the end of this page). They
are **not assigned yet**; the lead note says when. `--add --dry-run` wrote nothing and agrees with the lead's gate
counts: 521 usable (377 in 2025-26 other, 138 in 2026-27 other, 6 of the focus programme), about 174 held out.

**Assigned in slice E4 (4 Dec 2026, batch `2026-12-05`).** All 8,026 later games got their set by the same rule,
before any fit: 7,912 pass the production gate (canonical row order) and 114 are excluded. The register now lists
8,063 games: 5,298 development, 2,650 held out (33.3 %), 115 excluded. The 37 games of the draw did not move.
`results/product/split.json` holds the counts by stratum and the new hash; `split_games.py --check` says ok.

## 5. The slices

### E1. Production state fold (`src/msu_alpha/state/`)
- **Files.** `lake/keys.py` (ids and hashes of `cross_item.ids`: event, transition, segment, possession, config
  hash, code version, output key). `state/machine.py` (state machine and constants, loaded into an object, no
  module global). `state/adapter.py` (source rows to neutral rows: a side from the pull's own rows, never from a
  name; row order; coverage; credited points). `state/typer.py` (rows to typed transitions). `state/fold.py`
  (transitions to segments, the as-of read, segment checks). `state/possessions.py` (possessions, chances,
  balance). `state/gate.py` (break classes and the game gate). `state/views.py` (team-keyed and focus views).
- **Called by other slices.** `fold_game(game, plays) -> Fold`; `game_gate(fold, params) -> row`;
  `passes_gate(row)`; `as_of(segments, period, game_clock_s)`; `focus_game(game, focus_team_id)`.
- **Oracle, in tests only.** `tools/state/k09_fold.py` and `tools/specgen/platform/fold_all.py`. Tests in
  `tests/state_prod/`: hand-built games, their mirrors and recoded copies, made-up games that must fail the gate,
  a shuffle of the rows inside one clock reading, and a private test of every held game against the oracle.
- **Acceptance.** The first 37: 19,226 transitions, 74,137 segments and every gate row equal to the oracle,
  0 cells differ. Statuses: 36 `ok_with_gaps`, 1 `broken_attribution`; lineup 34 `ok`, 3 `unreliable`. Every
  later game the oracle folds: equal too, reported by set. ACC-DP-TN-9 (games of two other teams) is run.
  ACC-DP-TN-2, 3, 5, 6, 7, 8 and 10 hold on production code with the prototype's numbers. TN-4 stays failed
  (possession balance, 12 of 36 games), as in the pack. Median fold time at most 0.2 s.
  95 % rule: a census, flagged seen before the split. On new games: 0 machine-gate failures in n games.
- **Left out.** The state-machine proposals (HP-5, SP-4 to SP-7): the pack changes first. The anchored and
  blind passes, the clock map from the scorebug, live mode. Play-by-play corrections.

### E2. Lake and query layer (`src/msu_alpha/lake/`)
- **Files.** `paths.py` (private root guard, layout of `cross_item.layout`). `parquet.py` (one file and one row
  group per partition, sorted, footer metadata, temp name then rename). `catalog.py` (stage runs, pointers,
  snapshots, version files). `stages.py` and `runner.py` (the stage graph of the pack without `pbp_diff` and
  `change_sets`; a stage whose key exists is skipped; the pointers of a game move together). `lineage.py` (a row
  back to files, rows, config hash and code version; the trace of a served value). `sql/` (the eleven grain
  views and focus macros for DuckDB). `bindings.py` (a binding compiled to SQL, tied to the registry formula by
  a hash). `query.py` (sessions and the entry point). `split.py` (done). Tool: `tools/product/build_lake.py`.
- **Called by other slices.** `open_session(lake, as_of=None) -> Session`, bound to one snapshot.
  `Session.metric(metric_id, grain, keys, filters, parameters, as_of_event, variant) -> rows` with value, unit,
  status, n, rows read and left out, interval with level and method, box source, snapshot id, lineage handle.
  `runner.build(games)`, `lineage.trace(handle)`, `split.load()`, `split.set_of(register, source, game_id)`.
- **Statuses.** The six of the pack: ok, below_min_n, undefined, no_data, not_bound, stale_binding. `withheld`
  (gate failed, lineup unreliable, not accepted) is pack change PC-E-1; it is built only after its journal line.
- **Oracle, in tests only.** `tools/specgen/platform/query_layer.py`, `lineage.py`, `dplib.py` and their results.
- **Acceptance.** ACC-DP-QL-1 to 10 and 12 to 15 hold on production code: the 46 required ids (70 bound) answer
  by id; 54,830 of 54,830 served rows equal the second computation. ACC-DP-QL-11 becomes testable and must hold:
  DuckDB itself runs the SQL. ACC-DP-LN-1 to 8 hold. LN-9 and LN-10 are reported and stay failed until decided.
  Re-run on unchanged input: 0 files written, 0 pointer lines added, every partition byte-equal in two clean
  builds. Each of the ten common queries within 5 s. All census rows.
- **Left out.** Diffs, change sets and stat corrections (item 4 of the pack; slice E6). Any fetch: raw pulls are
  registered from the files already held. Season tables stay views. Frame tables.

### E3. Metrics (`src/msu_alpha/metrics/`)
- **Files.** `registry.py` (ids, tier, formula, unit, parameters of `config/metrics.yaml`). `bindings/<category>.yaml`
  (one binding per metric id). `stages.py` (the tables the lake lacks: shots, free throws, fouls, turnovers,
  rebounds, timeouts, state by second, foul state; rosters and ratings from held files). `coverage.py` (every
  entry in one class). `reference.py` (served against the official box and the private reference values).
  Tool: `tools/product/metrics_report.py`, which writes `results/product/metrics.json`.
- **Called by other slices.** `registry.load()`, `coverage.classify(registry, session)`, `reference.compare(...)`.
- **Scope.** The entries with computable_now = yes in the box tier (308) and the play-by-play tier (21): 329.
  The prototype serves 69 of them, 76 more are bindable on its lake, 182 wait on a table, 2 on a source not held.
- **Oracle, in tests only.** The prototype's bindings and second computation; `docs/stats/` for what was
  reproduced; the 88 private checks of `stats_l4` (44, 24 and 20).
- **Acceptance.** All 329 entries in exactly one class; an entry not served names its missing table or source.
  Pass mark: at least 145 served by id (69 + 76); the rest served as their tables are built, or counted.
  Counting stats read from the official box: 100 % equal. Fold against box: every difference counted per
  metric with cause `box_vs_pbp`. Private reference: 0 differences of cause `binding_fault` or `unknown`; every
  other difference has a cause from a fixed list (rounding of the published value, another formula variant,
  source error). Bindings are written and debugged on development games. The held-out games are read once per
  registry release, logged, and reported apart with the share of games fully equal and its exact interval.
- **Left out.** Tracking, market and external tiers. The 447 entries marked after_pbp, except those whose table
  this slice builds; they are counted. Opponent-adjusted ratings (need all Division I games).

### E4. Win probability (`src/msu_alpha/predict/`)
- **Files.** `features.py` (state on a 30 s grid of the game clock: seconds left, margin, side with the ball,
  bonus, timeouts, pre-game line; no team and no player identity). `baselines.py`. `model.py` (family WP-1:
  logistic model on a few features, numpy and scipy only). `walkforward.py`. `score.py` (Brier, log loss, 10-bin
  ECE, intervals by game, games needed). `market.py` (closing line to probability; market prices when stored).
  `card.py` (model card, R-PR-16). Tools: `tools/product/fit_wp.py`, `tools/product/score_heldout.py`.
- **Called by other slices.** `win_probability(session, game_id, model_version) -> rows` (period, clock,
  probability, band); `score.by_game(predictions, outcomes)`.
- **Inputs.** The closing spread is in the held licensed lines file for 22 of 23 development games and 12 of
  13 held-out games. Nothing is stored yet under `~/MSU-Alpha-3-private/markets` beyond probes. The source's
  own win probability in the play rows is a comparator only, never a feature. So are end-of-game fields.
- **Method, fixed before any fit.** Fit on development games only. Model choices by walk-forward by date
  inside the development set (first fit on the 8 earliest games). Baseline B0: the pre-game probability held all
  game (0.5 without a line). Baseline B1: a random walk of the margin with the closing line as drift and a
  published variance, nothing fitted. Then one fit on all 23 development games and one logged score on the
  held-out games (R-PR-04: once per family, with the date). A second number scores each held-out game with the
  fit on development games dated before it.
- **Pass marks, written 4 Dec 2026 before any fit.** PM-1: mean over held-out games of (Brier of WP-1 minus
  Brier of B1) below 0, with the upper end of its 95 % interval below 0. PM-2: ECE at most 0.03 overall and
  0.05 in the last 240 s (R-PR-05a, R-PR-11), judged at the upper end of the 95 % game-bootstrap interval.
  PM-3: 0 swings above 0.25 between two rows without a score, turnover or foul, and the last row equals the
  result, on every held-out game. Market comparison: reported with n and interval; no edge claim under 200
  priced events (R-PR-08).
- **Expectation.** 13 held-out games are too few for PM-2 and probably for PM-1. With the pull of 4 Dec
  assigned (about 187 held out) PM-1 may be in reach. Either way the output states the method, the intervals
  and the games needed for each mark. Nothing is tuned to pass.
- **Left out.** Possession value, margin and total distributions, 5-minute windows, props, the simulation
  engine, live refresh (R-PR-09), a ratings baseline (the held ratings file is end of season: it would leak).

### E5. Post-game report (`src/msu_alpha/report/`)
- **Files.** `postgame.py` (the elements of VW-RPT-03 in order; each number is an answer of the query layer).
  `numbers.py` (the display contract: official with source and as-of; estimate with n, interval and level;
  model with band and version; descriptive with n and the word; "too few" below the minimum n; unknown).
  `render.py` (one self-contained HTML file, inline style and drawings, no network, usable at 375 px).
  `lint.py` (the view rules on the rendered elements). `synthetic.py`. Tool: `tools/product/build_reports.py`.
- **Called by.** `build_report(session, game_id) -> Page`; `render(page) -> str`; `lint(page, view_record)`.
- **Oracle, in tests only.** `tools/specgen/views/vwlib.py` for the view record and its lint.
- **Acceptance.** A page for each of the 37 held games in `~/MSU-Alpha-3-private/product/reports/`. The
  excluded game gets the page with the official box and the reason. First version as the view record says: banner,
  data basis, box and factors, player lines, tree, shot charts from play-by-play, lineups, the play-by-play
  transition columns, notes, stat corrections. Video sections say "no video". Every number carries its metric
  id and lineage handle, and equals a fresh call of the query layer: 0 differences (ACC-VW-N3). 0 numbers
  without the parts of their class (ACC-VW-N2). 0 lint problems for this view (ACC-VW-1, G2, P1, S1 at 375 px).
  Build time per page reported (ACC-VW-L1). A page of a made-up game is in `results/product/`.
- **Left out.** Clip links and anything that needs video. The player card, the edge report and the live panel
  (slices E7 and later). The win-probability section follows open point 6.

## 6. Open points for the owner

The standing instruction is to take the recommended answer and record it. Each one below is the working answer;
Aldemir can overrule any of them.

1. **R-PR-04 against the data we hold.** It keeps all of 2025-26 out of every fit, and 2025-26 is most of what
   we hold. Recommended and taken: the split by game of section 4 stands in for it for in-game models; "scored
   once per family, date logged" stays; E4 adds a forward cut (fit on 2025-26 development games, score on
   2026-27 held-out games). The row needs rewording.
2. **More games.** 13 held-out games cannot carry a 95 % claim for most rates. The pull of 4 Dec answers most
   of it. Recommended and taken: its games are assigned as the lead note says, and stream A keeps storing
   Division I games where the terms and the call budget allow. Stream E states the games needed after E4.
3. **The K09 harness** (owner, 19 Oct: remove `tools/state/` and `tests/state/` when production starts).
   Recommended and taken: keep both as the oracle until E1 and E2 have passed their independent checks. Then the
   lead removes them, and the private signature files of E1 keep the comparison alive.
4. **`withheld` as a status of an answer** (PC-E-1). Recommended and taken: `answer_statuses` of the pack gets
   it before E2, with a reason (gate status, lineup status, not accepted).
5. **`holdout_touched` in run records** (PC-E-2). The gold pack and R-VA-11 name it; the schema lacks it.
   Recommended and taken: `stage_runs` gets it, with the count of held-out games read, before E2.
6. **Win probability in the report before it is accepted.** Recommended and taken: the section shows "unknown:
   not accepted, n = 13 held-out games" with a link to the private method report. The curve with its band
   appears when PM-1 to PM-3 are met. This keeps the view record's phase rule.
7. **State-machine proposals.** Recommended and taken: E1 reproduces the reference as it is. The proposals come
   afterwards as slice E1b, tried on development games, checked once on held-out games, pack first.
8. **One split for all streams?** No: the gold pack names the development recordings of the vision streams.
   Recommended and taken: this register serves the play-by-play parameters of stream E only.
9. **The gold pack is changing while this is written.** Its working copy now holds out every recording but
   three development recordings. The draw used the committed pack (8 registered games, all held out here). 22
   of the 23 development games of this split have a recording, so the new rule holds out at least 19 of them.
   `split_games.py --check` counts them once the gold list is rebuilt. Recommended and taken: the
   rule is read per layer, as its own text says. Stream E uses those games for play-by-play parameters only,
   never a clip or a video label; the gold sets test what is read from video. If Aldemir wants the strict reading,
   stream E fits only on development games without a recording; the pull of 4 Dec gives several hundred.

## 7. Notes for the lead

- PC-E-1 and PC-E-2 (points 4 and 5) are pack changes with a journal line, made by the lead before E2. Section 4
  does what gold open question OQ-GL-17 recommends: a private register, with counts and hash in the repo.
- The gate statuses of the split came from the prototype gate. E1 must give the same statuses, and
  `tools/product/split_games.py --check` must still pass after E1.

## Lead note, 4 Dec 2026: 531 more games arrived after this plan was written

Read this before building any slice. It does not change the plan; it changes how many games it runs on.

- **Held now: 568 games** (the 37 of the plan, codes P01 to P37 unchanged, plus P38 to P568): 35 + 386 of season
  2025-26 and 8 + 139 of 2026-27, Michigan State games and other Big Ten-team games. They are in the private folder
  of the pull of 2026-12-04 (one file per game under `plays/`, the same shape as the earlier pulls, plus game
  records and betting lines by season); its `README.txt` and `_bulk_manifest.jsonl` describe them. More games of
  all Division I (2025-26, by date) are being pulled and will arrive in a folder dated 2026-12-05.
- **Loaders:** the reference loader only finds game records in files named `*_games_msu*`. The production loader
  in `src/msu_alpha/` must read every held game record. Do not edit the reference tools for this.
- **The split:** the 37 games stay as split on 4 Dec. Every new game is assigned by the same rule (same seed,
  same strata, by game) when the production lake first stores it and before any model, threshold or metric check
  has seen its results. The private list and the public counts and hash are updated in the same step.
- **Order of rows:** the source returns rows in a different order inside one clock reading on every call. The
  fold must use the pack's own ordering rule and must give the same result for any order of rows within a clock
  reading; add a test that shuffles rows inside a second.
- **Gate on the new games** (reference fold, read-only run): 521 of 531 pass; 10 fail (6 wrong team credit, 2
  wrong final score, 1 too many gaps, 1 missing coverage). Failed games are in neither set.
- **What this changes for the slices:** E1 proves equality with the reference on all held games, not 37. E3 and
  E4 use every game that passes the gate: the win-probability model and every interval are computed on the larger
  sets, and the report says how many games each number rests on. E5 still writes pages for Michigan State games
  only. Betting lines for these games are in the same private folder and in the market store.

## Lead note 2, 4 Dec 2026: the all-Division-I pull is complete, 8,063 games held

- **Held now: 8,063 games.** 2025-26: 6,263 (35 Michigan State, 386 other Big Ten-team games, 5,842 other).
  2026-27: 1,800 (8 Michigan State, 139 other Big Ten-team games, 1,653 other). The 7,495 new games are in the
  private folder of the pull dated 2026-12-05; its `README.txt` describes the files.
- **Codes:** P01 to P568 are unchanged. The new games are P569 to P8063. Codes handed out while that pull was
  still running (an interim range P569 to P4024) are void: codes follow file-name order, and later files sorted in
  between. Nothing may store a code as a key; the key of a game is `(source, game_id)`, as the split already does.
  Any later pull goes into a new dated folder so that codes stay stable.
- **Gate on the new games** (reference fold, two random samples of 300): 595 of 600 pass (99.2 %); the failures
  are 3 wrong team credit and 2 wrong final score. The whole set still has to go through the production gate.
- **At the source:** 47 final games have no play-by-play; 694 games of 2025-26 have no shot locations; 18 end on
  a score that differs from the game record; 5 have every row on one side. Shot locations: 90.1 % of the 885,525
  field-goal attempts in the new games.
- **Betting lines:** a closing line exists for 5,722 of 5,726 held 2025-26 games with a conference on both sides
  and for 1,426 of 1,435 of 2026-27. Games against teams outside Division I have almost none.
- **Box scores:** Big Ten team and player box for both seasons are stored under names the reference loaders do
  not read (the loaders take only the newest box file); the production loader must read them by season.
- **The split:** add the new games with `tools/product/split_games.py --add --batch 2026-12-05` before any model,
  threshold or metric check sees them. The held-out share is drawn inside each stratum as before.
