# Data platform: the four priority items as requirements

Baseline 6 of 8. Pack version 0.1.1 of 2026-12-02; prototypes run 2026-12-02; page of 2026-12-02. Status: proposal under the build freeze (baseline 6 of 8). Requirements, decisions, schemas and algorithms, each run by a reference prototype on the 37 held games (20 Nov 2026; run again on 2 Dec 2026 after review loop 1); nothing is built in src/. Every number says whether it is measured (and where) or assumed (and why).

This page is generated from `config/data_platform.yaml`, `schema/platform_changes.yaml` and `results/platform_test/*.json` by `tools/specgen/platform/gen_doc.py` (prose from `tools/specgen/platform/doc_template.md`). Do not edit it by hand.

## 0. What this page is

The four data-platform items Aldemir picked on 19 Oct 2026 (inbox 011), written as requirements: (1) home / away storage so the system runs for any D-I game, (2) one SQL query layer that serves every stat by its metric-registry id, (3) row lineage, (4) play-by-play corrections pulled again and propagated. Each item is a set of exact rows with decisions, table schemas, numbered algorithms, parameters and acceptance tests, and each is proven by a small reference prototype on the play-by-play we hold (37 games; aggregates and game codes P01.. only in this repo).

- **For a short check-in:** read sections 1 and 2, then the questions in section 9. Everything else is the reference behind them.
- **For the requirements session:** the rows of sections 4.1, 5.1, 6.1 and 7.1 are in the format of the live requirements, ready to paste. The same rows are in `coord/requirements_inbox/013-data-platform-four-items.md`.
- **Nothing is built.** The build freeze holds: no file in `src/` was touched. The four prototypes are reference code under `tools/specgen/platform/` that proves the rows on the 37 games of play-by-play we hold.
- **Nothing is applied.** Every schema change, every change to the state machine and every edit to a live requirement row is a proposal (section 10).
- **Numbers.** Every number on this page is read from the pack or from a results file. A number is either measured (it names its results file) or assumed (it says why and what will replace it); section 8 lists which is which.
- **Games** are named by codes P01 to P37. No team name, no game id of a source and no play text is in this repo.

Contents: [1. The four items](#1-the-four-items-in-one-table) · [2. How the four fit together](#2-how-the-four-fit-together) · [3. Shared rules](#3-rules-shared-by-all-four-items) · [4. Team-neutral storage](#4-item-1-team-neutral-storage) · [5. Query layer](#5-item-2-one-sql-query-layer-by-metric-id) · [6. Row lineage](#6-item-3-row-lineage) · [7. Corrections](#7-item-4-play-by-play-corrections) · [8. Measured and assumed](#8-what-is-measured-and-what-is-assumed) · [9. Open questions](#9-open-questions-for-aldemir) · [10. Follow-up edits](#10-follow-up-edits-outside-this-page) · [11. Journal](#11-journal)

## 1. The four items in one table

| Item | Aldemir's ask | What is now exact | What the prototype proved | What is still open |
|---|---|---|---|---|
| **1. Team-neutral storage**<br>R-MD-35 | Home / away storage so the system runs for ANY D-I game (Aldemir, 19 Oct; D06 option A "home/away storage, MSU views"). | One rule for sides: home / away in wide state columns, team_id in long tables, the game row as the only place a side meets a team. The audit of 107 table specs with one disposition for each of 74 flagged columns. A game gate that gives every game a status. Focus views that take the team as a parameter. A class for every break. | 0 cells differ between the fold of a mirrored game and the mirror of the fold, in 37 of 37 games; the fold ran on all 37 with 0 untyped transitions and 0 segment breaks. | No game between two other teams is held (ACC-DP-TN-9). The possession balance fails in 12 of 36 games until the state-machine proposals are applied (ACC-DP-TN-4, OQ-DP-TN-5). The caps of the gate were set after seeing the held games, so only made-up games show that it rejects (OQ-DP-TN-7). |
| **2. One SQL query layer by metric id**<br>R-EN-18 | One SQL query layer that serves every stat by its metric-registry id (Aldemir, 19 Oct). | The lake layout. Eleven grain views. A binding per metric, compiled to SQL and tied to the registry's formula text by a hash. One entry point: metric(id, grain, keys, filters, parameters, as_of_event, variant). A status on every answer. A session bound to one snapshot. | 54,830 of 54,830 served rows equal a second computation; the 46 required ids (70 bound) answer by id through the one entry point. | DuckDB itself has not run the SQL; SQLite ran the same text through a shim (ACC-DP-QL-11). 69 of the registry's 402 computable-now entries are served; 182 need a table the lake does not have yet. stat_corrections does not yet hold what this layer serves (ACC-DP-PV-9, failed). |
| **3. Row lineage**<br>R-EN-19 | Row lineage (Aldemir, 19 Oct): from any number back to the rows, files, config and code it came from. | A stage graph with declared reads. A run record per stage execution. A lineage class per table (file, key, range, rule, partition). Ids made from content. Resolution inside a snapshot. The trace from a served value to raw play rows. | 1,841 of 1,841 sampled rows (1 % of each of 18 tables) resolve to input files, input rows, config hash and code version; 880 of 880 partitions are byte-equal in two builds. | Lineage costs 28.8 % of the partition bytes against a planned 20 % (ACC-DP-LN-9), and chains reach 6 to 8 hops against the 5 of R-DQ-04 (ACC-DP-LN-10). Both wait on a decision. |
| **4. Play-by-play corrections**<br>R-SY-20 | Play-by-play corrections pulled again and propagated (Aldemir, 19 Oct). | Pull, version and diff, matched on the source's own play id. A full re-fold with a change set by row identity. Re-score by declared inputs. A stat correction for every value already shown. As-of reads that never change for the past. | 876 of 876 synthetic corrections on 37 games: the incremental result equals a clean build (7,884 files, 0 unequal). A median of 1.1 % of a game's derived rows changes (the size of the change set); the run rewrites a median of 98 % of them, because a stage that runs writes its whole partition. | 216 of the 876 corrected versions fail the game gate and would be withdrawn, not served: the score kinds, whose game record is not corrected with them (OQ-DP-PV-5). stat_corrections does not hold what the query layer serves (ACC-DP-PV-9, failed). No real correction is held: all 876 are synthetic (ACC-DP-PV-8). The clock-overlap wording of R-SY-20 is false as written (253 of 876 trials change rows after the changed range) and needs the reworded row (OQ-DP-PV-3). |

30 requirement rows and 45 acceptance rows: 37 met, 4 failed and kept as failed, 4 not yet testable. 32 open questions, each with a recommended answer (section 9).

| Item | Requirement rows | Acceptance rows | Met | Failed | Not yet testable |
|---|---|---|---|---|---|
| Team-neutral storage | 7 | 10 | 8 | 1 | 1 |
| One SQL query layer by metric id | 8 | 15 | 14 | 0 | 1 |
| Row lineage | 8 | 10 | 8 | 2 | 0 |
| Play-by-play corrections | 7 | 10 | 7 | 1 | 2 |
| **All four** | **30** | **45** | **37** | **4** | **4** |

The 8 rows that are not met, each kept visible:

| Acceptance row | Status | What it measures | What was found, or why it cannot run | Waits on |
|---|---|---|---|---|
| ACC-DP-TN-4 | **failed** | final score equal to the game record; points of all possessions equal to the final score; largest possession difference per period group | final score equal in 36 of 36 games (37 of 37 over all games); points of all possessions equal to the final score in 36 of 36; possession difference over 1 in 12 of 36 games (largest 3) | OQ-DP-X-3 |
| ACC-DP-TN-9 | not yet testable | the machine gate and the game gate on a game the focus programme does not play | We hold no game between two other teams and this baseline makes no network call (OQ-DP-TN-1). Name-blindness and the mirror test are the evidence until then. Two couplings to the focus programme are stated, not hidden. One is data: one team id is in all 37 held games, and the two games-list files hold that team's schedule only. One was code and is removed in 0.1.1: the loader found a game record only in a file whose name carries the programme (\*\_games_msu\*), so the first game of two other teams would have stopped item 1 and, through it, items 2 to 4. The loader now reads any games file and finds the record by game id; a game without a record gets pbp_status missing_record. Tested with the record file renamed (tests/platform/test_team_neutral.py). | OQ-DP-TN-1, OQ-DP-X-2 |
| ACC-DP-QL-11 | not yet testable | the prototype's SQL run by DuckDB itself | DuckDB is not installed in the test environment (import fails, 20 Nov). The SQL text is run by SQLite through the shim and is checked to stay inside the dialect both share. The script DuckDB would run for a session is written by query_layer.py --emit-duckdb and has never been executed; OQ-DP-QL-1. | OQ-DP-QL-1 |
| ACC-DP-LN-9 | **failed** | lineage bytes per row and as a share of partition bytes | 17 bytes per row; 28.8 % of the partition bytes (key columns 16.6 %, manifests 5.8 %, run records 6.4 %); 22.4 % without run records | OQ-DP-LN-4, OQ-DP-X-3 |
| ACC-DP-LN-10 | **failed** | largest hop count of the manifest chain and of the row chain down to the raw pull (hops in the unit of rule X-18) | manifest chain: at most 5 for the 13 tables of a snapshot (5 for the two box tables), 6 for change sets and stat corrections. Row chain: 6 for a player box row, 7 for a served value, 8 for a stat correction | OQ-DP-LN-3, OQ-DP-X-3 |
| ACC-DP-PV-8 | not yet testable | real re-pulls: games with a pull in each due slot; real diffs by class | No game was pulled twice from the per-game endpoint and this baseline makes no network call (OQ-DP-PV-1). The only overlap held (5,368 shooting rows through two endpoints, one to two days apart) shows 0 rows differing. | OQ-DP-PV-1, OQ-DP-X-2 |
| ACC-DP-PV-9 | **failed** | stat_corrections rows against the served answers that differ between the session before and the session after a correction; the rows the stage writes against a clean build of the corrected file; rows for a cosmetic change | Against what is served (37 games, one correction each, 70 ids): 4,546 served answers changed on 3,748 keys. 418 moved; 4,128 were withdrawn, because 10 corrected versions fail the gate as broken_score and every fold-derived value of those games goes. The 486 stored rows hold 163 of the 3,748 keys, miss 3,585 and hold 323 keys whose served value did not change (the official box is served first). Equal in 9 of 37 games. The mechanism alone, on 44 stand-in expressions over the fold's box rows: the rows equal the values that differ against a clean build in 876 of 876 trials (11,421 rows; 11,753 of 144,912 values recomputed; 6,527 of the rows in trials whose version the gate withdraws); 0 rows in 37 cosmetic control trials | OQ-DP-PV-9, OQ-DP-X-3 |
| ACC-DP-PV-10 | not yet testable | official box: pulls stored as versions, box diffs logged with old and new value; dependent outputs re-run within rerun_within_days of a changed version | No official box was pulled twice and no schedule runs under the build freeze. The box side of R-SY-20 is carried over from the live row and not designed in this pack: no box version table, no box diff, no prototype (OQ-DP-PV-8). Stated here so that the two clauses are not lost. | OQ-DP-PV-8 |

## 2. How the four fit together

The four items are one pipeline seen from four sides. Item 4 says what a pull and a version are. Item 1 says how the fold stores what it reads. Item 2 says how a stored row becomes a number someone asks for. Item 3 says how that number finds its way back to the bytes of the pull. One id scheme, one vocabulary and one lake layout hold them together (section 3).

### 2.1 The path of a row

The stage graph of the prototype pipeline, in run order. Every stage declares the tables, config keys and code files it reads; a run checks the declaration against what it reached (14 stages, 0 cycles, 0 tables with two writers, 0 stages reaching a file they do not declare). Rows are those of the lake that holds all 37 held games with one synthetic correction each.

| Step | Stage | Reads | Writes | Lineage class | Rows in the lake | A row is known by |
|---|---|---|---|---|---|---|
| 1 | `raw_register` | `raw_file` | `raw_pulls` | file | 78 | `pull_id` |
| 2 | `pbp_parse` | `raw_pulls` | `pbp_plays` | key | 17,807 | pbp_version_id + position in the pull |
| 3 | `pbp_diff` | `pbp_plays` | `pbp_diffs` | key | 3,128 | `diff_id` |
| 4 | `events_from_pbp` | `pbp_plays`, `games` | `events` | key | 17,807 | `event_id` |
| 5 | `state_fold` | `events`, `games` | `state_transitions` | key | 19,221 | `transition_id` |
| 5 | `state_fold` | `events`, `games` | `state_segments` | key | 74,121 | `segment_id` |
| 6 | `games_ingest` | `raw_pulls` | `games` | key | 37 | `game_id` |
| 7 | `team_box_ingest` | `raw_pulls` | `team_box` | key | 70 | `game_id`, `team_id` |
| 8 | `player_box_ingest` | `raw_pulls` | `player_box` | key | 396 | `game_id`, `player_id` |
| 9 | `game_gate` | `events`, `state_transitions`, `games` | `game_gate_results` | partition | 37 | `game_id`, `pass`, `state_version` |
| 10 | `possessions_chances` | `state_transitions`, `games` | `possessions` | range | 5,062 | `possession_key` |
| 10 | `possessions_chances` | `state_transitions`, `games` | `chances` | range | 6,319 | `chance_key` |
| 11 | `lineup_stints` | `state_segments`, `games` | `lineup_stints` | range | 1,941 | `stint_key` |
| 12 | `box_from_pbp` | `events`, `lineup_stints`, `possessions`, `games` | `team_game_pbp` | rule | 74 | `team_game_id` |
| 12 | `box_from_pbp` | `events`, `lineup_stints`, `possessions`, `games` | `player_game_pbp` | rule | 789 | `player_game_id` |
| 13 | `change_sets` | `events`, `state_transitions`, `state_segments`, `possessions`, `chances`, `lineup_stints`, `team_game_pbp`, `player_game_pbp` | `change_sets` | key | 7,417 | `change_set_id` |
| 13 | `change_sets` | `events`, `state_transitions`, `state_segments`, `possessions`, `chances`, `lineup_stints`, `team_game_pbp`, `player_game_pbp` | `stat_corrections` | key | 486 | `stat_correction_id` |
| 14 | `metric_serving` | `team_game_pbp`, `player_game_pbp`, `team_box`, `player_box`, `possessions`, `chances`, `lineup_stints`, `events`, `games`, `game_gate_results` | `metric_value_log` | rule | 5,588 | `lineage_handle` |

The catalogue tables (`stage_runs`, `stage_outputs`, `current_pointers`, `pbp_versions`, `pbp_version_pulls`, `snapshots`) are written by the runner around every stage, not by a stage.

### 2.2 One possession, from the pull to a number and through a correction

1. **The pull (item 4).** The response of the source is stored as bytes under its sha256 and registered as a pull (`pull_id`: an event). Its play rows in canonical form give the version (`pbp_version_id`: content). Measured: 37 pulls, 17,798 play rows, 0 duplicate play ids of the source. The same file registered a second time is 2 pulls, 1 version and 0 new partitions (37 of 37 games).
2. **Events and the fold (item 1).** Each play row becomes an event whose id comes from the source's own play id (`event_id`). The fold reads one game row and one version, no team name and no focus team, and writes typed transitions and segments with sides home and away. Measured: 19,226 transitions, 74,137 segments, 0 untyped, 0 segment breaks. Folding the mirrored game gives the mirror of the fold in 37 of 37 games, 0 cells different. The output key of the fold is the state version (`state_version`).
3. **The game gate (item 1).** The game gets a status before anything is served: 36 `ok_with_gaps`, 1 `broken_attribution`. A fold-derived value of a game that failed the gate is answered `no_data`, and a focus view gives no row of it (rule X-16). The gate also asks that every period is covered by rows (largest stretch of clock without a row on the held games: 43 s, cap 120 s) and that the points sit on rows of the side that scored them (36 of 37 games).
4. **The possession row (items 1 and 3).** A possession is opened by a transition, and its identity is made from that transition (`possession_key`); its number is an ordinal next to the key (rule X-4). The row names the transition that opened it and the transition that closed it, and rests on every row from the one to the other, both included (rule X-11). Measured: 5,062 possession rows; for 5,062 of 5,062 the inputs by this rule equal a brute-force list (every input row of a game deleted once). 5,025 rows also hold values carried in from before their range (the number, the two scores at the start, the side).
5. **The lake (item 2).** The row is written to `<lake>/processed/<table>/stage=<stage id>/key=<output_key>/game_id=<game_id>/pass=<pass>/part-0.parquet` with a manifest and a pointer line. Measured: 477 partitions, 477 with a manifest, 0 without a pointer, 477 byte-equal in a second build.
6. **A metric by id (item 2).** A view or a dashboard asks `metric(id, grain, keys, filters, parameters, as_of_event, variant)` and nothing else. The possession feeds `v_possession` and the team-game row; the binding of the id is compiled to one SQL text. In the made-up example below `M-SHOOT-011` (Effective field goal percentage (eFG%)) at grain `team_game` answers value 75 percent, n = 6, status `below_min_n`, box source `pbp_fold`, with a lineage handle. On the held games 54,830 of 54,830 served rows equal a second computation that shares no code with the views.
7. **Lineage (item 3).** From the served value the handle opens the snapshot, the snapshot names the partitions, the row names its input rows by its lineage class, and the walk ends at play rows at their position in a raw file whose bytes hash to what the pull row says. The made-up value takes 4 hops to the raw pull and reaches 6 raw rows. On the held games 1,841 of 1,841 sampled rows of 18 tables resolve.
8. **A correction (item 4).** A later pull with different play rows is a new version. The two versions are diffed on the source's play id, the game is folded again whole, each table gets a change set by row identity, the pointers of the game move together, and every served value that moved gets a stat correction. The old version is not touched: 0 of 9,636 old files changed, and 1,526 of 1,526 rows of the snapshots before a correction still resolve, none to the new pull. A 1-point fix changes the stored score at the start of this possession when it comes later in the game: a made 2 that becomes a 3 changes a median of 49 % of the game's possession rows, against 1.1 % of its segment rows (resolution C11). A re-credited rebound changes 0.0 % of the possession rows. A corrected version passes the game gate again before it is served: 216 of 876 synthetic corrections give a version the gate withdraws (the score kinds, whose game record was not corrected with them; OQ-DP-PV-5).

**The made-up trace** (two hand-built games; the play text is invented, not licensed; hand-built game of 27 rows: the clock-gap cap of the game gate is lifted to 1200 s for it (its clock has stretches of over a thousand seconds without a row); every other gate step ran as written):

| Position in the made-up file | Made-up play text |
|---|---|
| 2 | h2 makes three point jumper |
| 5 | h2 misses jumper |
| 16 | h6 makes jumper |
| 20 | h3 makes layup |
| 22 | h4 misses jumper |
| 24 | h5 makes tip in |

Registry formula: eFG% = 100 \* (FGM + 0.5 \* 3PM) / FGA  (identical: 100 \* (2PM + 1.5 \* 3PM) / FGA; Synergy aFG% = ((PTS - FTM) / FGA) / 2); shot rows counted only where is_fga = made OR NOT fouled (M-SHOOT-003). Components added up again from the raw rows: `c_fg3m` = 1, `c_fga` = 6, `c_fgm` = 4; value 75.

<details><summary><b>The compiled SQL text of this value</b></summary>

```sql
WITH c AS (SELECT game_id, team_id, COUNT(*) AS n_rows, SUM(CASE WHEN (fg3m) IS NOT NULL AND (fga) IS NOT NULL AND (fgm) IS NOT NULL THEN 0 ELSE 1 END) AS n_rows_left_out, SUM(CASE WHEN box_source = 'official' THEN 1 ELSE 0 END) AS n_official, SUM(CASE WHEN (fg3m) IS NOT NULL AND (fga) IS NOT NULL AND (fgm) IS NOT NULL THEN fg3m END) AS c_fg3m, SUM(CASE WHEN (fg3m) IS NOT NULL AND (fga) IS NOT NULL AND (fgm) IS NOT NULL THEN fga END) AS c_fga, SUM(CASE WHEN (fg3m) IS NOT NULL AND (fga) IS NOT NULL AND (fgm) IS NOT NULL THEN fgm END) AS c_fgm FROM v_team_game WHERE ($f_box_source IS NULL OR box_source = $f_box_source) AND ($f_game_id IS NULL OR game_id = $f_game_id) AND ($f_opp_team_id IS NULL OR opp_team_id = $f_opp_team_id) AND ($f_season IS NULL OR season = $f_season) AND ($f_side IS NULL OR side = $f_side) AND ($f_site IS NULL OR site = $f_site) AND ($f_team_id IS NULL OR team_id = $f_team_id) AND ($f_win IS NULL OR win = $f_win) AND ($a_before_tip_utc IS NULL OR tip_scheduled_utc < $a_before_tip_utc) GROUP BY game_id, team_id) SELECT game_id, team_id, 100 * (CAST((c_fgm + (0.5 * c_fg3m)) AS DOUBLE) / NULLIF(c_fga, 0)) AS value, c_fga AS n, n_rows, n_rows_left_out, n_official, c_fg3m, c_fga, c_fgm FROM c ORDER BY game_id, team_id
```

</details>

**What a correction changes, and what it computes again** (synthetic corrections on every held game). Rows changed is the size of the change set: the share of a game's derived rows inserted, retracted or changed. Rows rewritten is the compute: a stage that runs, runs on the whole game and writes a whole partition, so every row of a table whose stage ran is computed and written again.

| Correction kind | Trials | Rows changed, median | Largest | Rows rewritten, median | Gate status of the corrected version |
|---|---:|---:|---:|---:|---|
| `clock_move` | 111 | 0.49 % | 1.2 % | 98 % | 108 `ok_with_gaps`, 3 `broken_attribution` |
| `foul_changes_team` | 108 | 1.44 % | 2.7 % | 98 % | 108 `ok_with_gaps` |
| `insert_substitution` | 108 | 1.13 % | 4.3 % | 91 % | 108 `ok_with_gaps` |
| `insert_turnover` | 108 | 1.10 % | 1.4 % | 98 % | 108 `ok_with_gaps` |
| `recredit_rebound` | 108 | 0.09 % | 0.1 % | 89 % | 108 `ok_with_gaps` |
| `remove_made_shot` | 111 | 11.36 % | 22.0 % | 98 % | 108 `broken_score`, 3 `broken_attribution` |
| `swap_in_second` | 111 | 0.00 % | 1.3 % | 89 % | 108 `ok_with_gaps`, 3 `broken_attribution` |
| `two_to_three` | 111 | 10.74 % | 21.4 % | 98 % | 108 `broken_score`, 3 `broken_attribution` |
| **all trials** | 876 | 1.08 % | 22.0 % | 98 % | 648 `ok_with_gaps`, 216 `broken_score`, 12 `broken_attribution` |

## 3. Rules shared by all four items

### 3.1 The rule

One fact has one stored form, one identity and one history. Sides are home and away, never "us". A row's identity comes from what it is, never from when it was computed. Every output names the inputs, the config and the code it came from, and a corrected input makes a new version next to the old one, never an overwrite.

### 3.2 One id and version scheme

H(x) is the hex sha256 of the canonical JSON of x; an id is its prefix, a hyphen and the first 16 characters. `tools/specgen/platform/dplib.py` implements every rule and the lint checks that the prefixes below are the ones the code uses.

| Id | Prefix | Made from | Carried by | Why |
|---|---|---|---|---|
| `pull_id` | `pl` | source; endpoint; request_key; fetched_at_utc; body_sha256 | `raw_pulls`, `pbp_version_pulls` | A pull is an event: the same bytes fetched twice are two pulls with one body_sha256. |
| `pbp_version_id` | `pv` | source; game_id; plays_sha256 | `pbp_versions`, `pbp_plays`, `pbp_version_pulls`, `pbp_diffs` | A version is content: two pulls with the same rows in the same order are one version; a reverted correction returns to the old id. Events do not carry it: a cosmetic change is a new version with the same events, so the link is the partition manifest and pbp_versions.fold_input_sha256 (measured: 37 of 37 cosmetic controls). |
| `config_hash` | `cf` | {config path: the PARSED value of each key the stage declares} | `stage_runs`, `stage_outputs` | A comment, a journal line or a key the stage does not read changes nothing. |
| `code_version` | `cv` | [repo path, sha256 of the file] for each code file the stage declares, sorted; sha256 of the lockfile | `stage_runs`, `stage_outputs` | Only the stages whose code changed get new keys. The git commit is stored as information, never as a key. |
| `output_key` | `ok` | stage id; code_version; config_hash; [input name, slice hash] sorted | `stage_outputs`, `current_pointers`, `change_sets` | R-EN-09. Input keys are hashes of the slices the stage reads, so an upstream change it does not read does not re-run it. |
| `state_version` | `sv` | the hex part of the output_key of stage state_fold | `stage_outputs`, `current_pointers`, `game_gate_results` | The state version of a game is the output key of its fold, under the name the state tables already use. State rows do not store it: a key is not content (a comment in a code file gives the fold a new key and the same rows). Views show it from the partition key. This is the one definition for every baseline. The live-state baseline defines the same id as a hash over the transitions and stores it as a column (fields_meta LS-KEY-03, schema/live_state_changes.yaml); the two must become one, and that file is not this baseline's to edit (follow-up FU-10). |
| `snapshot_id` | `sn` | [table, game_id, pass, output_key] for every partition the session is bound to, sorted | `metric_value_log`, `stat_corrections`, `snapshots` | Names exactly which outputs a query read. The id is a hash, so table snapshots keeps the list it stands for; without it a lineage handle cannot be opened once a pointer has moved. |
| `run_id` | `run` | UTC start time; 8 random hex characters | `stage_runs` | A run is an event, not content. It is the only id that is not content-derived and it is never written into a row of a content partition. |
| `event_id` | none | game_id; source; source_play_id | `events` | R-EN-11: readable, joined with colons, from the source's own play id. A clock correction keeps the id, so a diff says changed, not removed and added. |
| `transition_id` | `tr` | game_id; pass; trigger event id = state_transitions.source_event_id (the word game for the opening transition); ttype; k = 0-based count of earlier transitions of the same ttype from the same trigger | `state_transitions` | No clock and no order index inside: a moved or inserted row does not rename its neighbours (proposal HP-3 of schema/platform_changes.yaml against the K09 harness rule). Open: a transition written for a group of rows takes the last row of the group as trigger, so two rows that swap inside a second can rename it (14 of 876 trials; proposal HP-9 takes the smallest play id). |
| `segment_id` | `sg` | game_id; pass; dimension; dim_key; opened_by_transition_id | `state_segments` | A segment is the value one transition opened (SEG-04). When only its end or its value moves it is the same segment, changed. |
| `possession_key` | `po` | game_id; pass; transition_id that opened the possession | `possessions`, `chances` | Identity from the opening event. The possession number is an ordinal next to it. |
| `chance_key` | `ch` | game_id; pass; transition_id that opened the chance | `chances` | As possession_key. |
| `stint_key` | `st` | game_id; pass; side; transition_id that opened the stint | `lineup_stints` | As possession_key; side because both lineups can change on one transition. |
| `player_game_id` | `pg` | game_id; pass; team_id; player_id | `player_game_pbp`, `change_sets` | Row id of player_game_pbp (column row_id), named by change sets and by rule-class lineage; the table is also keyed by the four columns. |
| `team_game_id` | `tg` | game_id; pass; team_id | `team_game_pbp`, `change_sets` | Row id of team_game_pbp (column row_id), as player_game_id. |
| `diff_id` | `df` | from pbp_version_id; to pbp_version_id | `pbp_diffs`, `pbp_version_pulls` | The diff of two contents is content. |
| `change_set_id` | `cs` | table; game_id; pass; from output_key; to output_key | `change_sets` | One change set per table and pair of outputs. |
| `binding_hash` | `qs` | the compiled SQL text of the metric binding, white space collapsed | `metric_value_log` | Two consumers that ask by the same id run the same text; the hash proves it. |
| `lineage_handle` | `mv` | metric_id; binding_hash; grain; entity keys; filters; parameters; as_of_event; snapshot_id | `metric_value_log` | The resolved request of one served value. Enough to recompute it and to walk to its input rows. |
| `stat_correction_id` | `sc` | metric_id; grain; entity keys; from snapshot_id; to snapshot_id | `stat_corrections` | One row per value that moved between two snapshots. |

### 3.3 One vocabulary

One word per thing, in all four items. The id column is the word with underscores. The lint rejects the words under avoid anywhere else in the pack.

| Word | Id column | Means | Not said |
|---|---|---|---|
| pull | `pull_id` | One fetch of one response from a source. An event: the same bytes fetched twice are two pulls. | fetch id, download id |
| version | `pbp_version_id` | One distinct content of a game's play-by-play. Two pulls with the same rows in the same order are one version. Said in full as play-by-play version where another version could be meant. | pull version, pbp revision |
| state version | `state_version` | The output key of the fold of a game, under the prefix sv. One per (game, pass, version of the fold input, config, code). | fold version, state revision |
| output key | `output_key` | The key of one stage output: stage, code version, config hash and the slice hashes of its inputs. | cache key, build id |
| config hash | `config_hash` | The hash of the parsed values of the config keys a stage declares. | config version, config id |
| code version | `code_version` | The hash of the code files a stage declares and of the lockfile. | code hash, pipeline version |
| run id | `run_id` | One execution of one stage. An event; never inside a content row and never part of a key. | job id, run number of a stage |
| snapshot | `snapshot_id` | Exactly one output per (table, game, pass): what a session reads and what lineage is resolved in. | data version, lake version |
| change set | `change_set_id` | The rows of one table that differ between two outputs of a game, by row identity and content. | delta table, patch set |
| lineage handle | `lineage_handle` | The resolved request of one served value. | value id, trace id |

### 3.4 Cross-item rules

| Rule | Text | Serves |
|---|---|---|
| X-1 | Content, not run. Every table is one of three kinds. content: a partition under an output key; no row and no file footer of it holds a wall time, a run id, a host name, an absolute path, a snapshot id, or the key of an output (its own or that of another output). between: rows about two outputs or two snapshots of one game (change_sets, stat_corrections); the from and the to key are the identity of the row and the only keys it holds, and it holds no time and no run id either. catalogue: an append-only log, which does hold times and run ids. Two runs on the same inputs write byte-identical files of the first two kinds (same writer version). One content table still breaks the rule and says so: game_gate_results.state_version (follow-up FU-5). The lint checks the kind of every new table and its columns (dplib.\_check_content_rule). | R-EN-16, R-EN-11 |
| X-2 | One key per stage output. output_key = H16 of (stage, code version, config hash, sorted slice hashes of the inputs). A stage whose key exists is skipped and logs skipped_cached. | R-EN-09 |
| X-3 | Side by side. A new version is a new folder under a new key. Nothing is overwritten, nothing is deleted without Aldemir's yes (R-RR-08). The current pointer is an append-only log. | R-EN-07, R-SY-20 |
| X-4 | Identity is not position. An ordinal (possession number, chance number, stint number, order inside a second, the values of the dimensions possession_seq and chance_seq) is stored as a column but never used inside an id, and a change that touches only ordinals is reported as renumber, not as change. | R-EN-11, R-SY-20 |
| X-5 | One form for sides. Wide state columns end in \_home / \_away; side enums are home, away, none; long tables are keyed by team_id; games.home_team_id and games.away_team_id are the only mapping. A grain view may show both forms; a stored table holds one fact once. | R-MD-35 |
| X-6 | Record time lives in the catalogue (pbp_versions.known_at_utc, current_pointers.known_from_utc). Views expose known_at_utc by joining it. Content partitions hold no time, or rule X-1 breaks. A live pass is no exception: the times at which a live run first knew and later confirmed a transition are facts about that run, so they belong in a catalogue log keyed by transition id and run id, never in a row of state_transitions. That log is not specified in 0.1.1; the live-state change set adds such columns to the content table and must be reconciled (follow-up FU-11). | R-MD-24, D19 |
| X-7 | A query session is bound to exactly one output per (table, game, pass) before the first query (snapshot_id). A version is never chosen by a WHERE clause a consumer could forget. | R-EN-18, R-SY-20 |
| X-8 | A break is counted, classified and kept. Classes: spec_fault (the machine or this pack is wrong; has a proposal), source_gap (the play-by-play lacks or contradicts something; by kind), label_fault (a team or player label of the source is wrong). | R-SY-06, R-RR-08 |
| X-9 | A change of config or code is a new key and a rebuild of the dependents, never a patch of stored rows. | R-EN-16 |
| X-10 | Licensed rows and anything built from them live under the private root (dplib.ensure_private refuses a path inside the repo). Public results pass dplib.assert_public_safe: aggregates and game codes only. A results file holds no hash and no id, and names a count n\_&lt;thing>. | R-DQ-05, R-EN-23 |
| X-11 | A range is closed. A row that names a from key and a to key rests on both and on everything between (possessions, chances, lineup stints). Read half-open, 13,245 of 13,322 range rows name the wrong inputs. | R-EN-19 |
| X-12 | Lineage, versions and pins belong to a snapshot, not to a file. Two snapshots can share a partition (78 do after one correction per game) and a manifest names only the run that first wrote it. The input rows of a row are read in the snapshot; a pin is resolved from the pointer logs. | R-EN-19, R-SY-20, R-EN-18 |
| X-13 | The current pointers of a game move together, after the last stage of the run has succeeded. A failed run moves none. A new pull is compared with the version under the current pointer, never with the last pull row. | R-EN-10, R-SY-20 |
| X-14 | A stage is what it declares. The tables, config keys and code files a stage reads are declared in the stage graph and checked against what a run reaches; an undeclared read is a fault even when the output is right. | R-EN-19, R-EN-09 |
| X-15 | A value computed downstream of a table is served next to it by a view, never written back into it (the gate status of a game, which v_game serves from game_gate_results; the possession of an event). The stage graph has no cycle. | R-EN-19, R-EN-18 |
| X-16 | The game gate is part of every query and of every focus view. A fold-derived value of a game that failed the gate is answered no_data, and a focus table macro gives no row of it; its rows stay in the grain views with the gate status. A row enters a value only when every component the value names is there on it, so a rate never takes its numerator from a game whose denominator is not served. | R-EN-18, R-FD-13 |
| X-18 | One unit for hops. A hop is one step from a row of one table to the row or rows of another table it rests on. The hop count of a row is the longest chain of such steps from the row down to the raw pull row, the last step from the play row (or the game or box row) to the pull included. A manifest chain counts partitions the same way. Every hop count of this pack and of its results files is in this unit and says which row it starts from: a count column of the box reads only events (4 hops for a served value), a player box row also rests on lineup stints, segments and transitions (6), a served value that reads minutes one more (7). | R-DQ-04, R-EN-19 |
| X-17 | Counts come from the state, not from its changes. Possessions per side are counted from every rise of possession_seq; a count by changes of side cannot see two possessions in a row for one side (53 in 4,928). | R-IV-15, R-SY-06 |

### 3.5 The lake layout

| Part | Path or rule |
|---|---|
| raw | &lt;lake>/raw/&lt;source>/&lt;endpoint>/&lt;YYYY>/&lt;MM>/&lt;DD>/&lt;fetched_at>\_&lt;sha256[:12]>.json.gz with every response header in the manifest line (the house style of src/msu_alpha/markets/raw_store.py) |
| processed | &lt;lake>/processed/&lt;table>/stage=&lt;stage id>/key=&lt;output_key>/game_id=&lt;game_id>/pass=&lt;pass>/part-0.parquet (R-EN-07) |
| manifest | &lt;lake>/processed/&lt;table>/stage=&lt;stage id>/key=&lt;output_key>/\_manifest.json = the stage_outputs row of the partition |
| pointer | &lt;lake>/catalog/current_pointers/&lt;table>/game_id=&lt;game_id>/pass=&lt;pass>.jsonl (append-only; the last line is current) |
| runs | &lt;lake>/catalog/stage_runs/&lt;YYYY-MM-DD>/&lt;run_id>.json (one file per run, never appended) |
| logs | &lt;lake>/catalog/raw_pulls.jsonl, pbp_versions.jsonl, pbp_version_pulls.jsonl, snapshots.jsonl, metric_value_log.jsonl (append-only, one line per row) |
| versions | &lt;lake>/catalog/versions/&lt;cv- or cf- id>.json (the parts behind a code version or a config hash; written once) |
| season tables | A season-grain output replaces game_id=&lt;id> by season=&lt;year>. In 0.1.0 season grains are views, so no such partition is written. |
| file rules | One Parquet file and one row group per partition for every play-by-play-tier table; rows sorted by the table's primary key; footer key-value metadata: schema_version, output_key, config_hash, code_version, content_hash. Temp name then rename (R-EN-10). |

### 3.6 The hash

Function: `sha256`. Canonical JSON:

- UTF-8 bytes; object keys sorted by code point; no white space; lists keep their order.
- Strings exactly as received (no Unicode normalisation, no trimming, no case change).
- Integers as integers. Floats in the shortest form that reads back to the same double; -0.0 is written 0.0. No NaN, no infinity (write null and a status).
- A value absent in the source is absent in the canonical form; an explicit null stays null. The two are different content.
- Where order is not content (a set of ids, the rows of a table) the caller sorts first, by the canonical JSON of the sort key. Where order is content (the play rows of a pull) the order is kept.
- One implementation is normative: dplib.canonical_json. A port must reproduce the test vectors of tests/platform/test_platform_spec.py.

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `id_hex_len` | 16 | hex characters | 64 bits. Ids are unique inside one game and pass (at most about 10^5 rows): the chance of any collision in a game is below 10^-9; every writer still asserts uniqueness and fails loudly. | definition: birthday bound n^2 / 2^65 with n = 10^5 gives 2.7e-10; the K09 harness already uses 16 characters for transition ids |
| `version_digest_len` | 64 | hex characters | Version ids are shown with id_hex_len characters; the catalogue row always stores the full digest next to it, so a clash of two short ids is detected, not silent. | definition: full sha256 digest |

### 3.7 Contradictions between live rows, resolved

| Id | Rows | The clash | Resolved |
|---|---|---|---|
| C1 | R-EN-19, R-DQ-04 | lineage from every output row, against no per-row lineage on frame tables | Lineage is resolved for every row and stored per partition; key columns only on event, transition, segment, interval and aggregate rows (lineage.lineage_classes). |
| C2 | R-SY-20, R-SY-15 | only where the changed clock range overlaps, against equals a full rebuild, against tables that used a changed value (the last clause came into R-SY-20 from the merged R-SY-12) | Full re-fold of the game, change set by row identity and content, re-run by declared inputs (DD-PV-3, DD-PV-4). The clock rule survives as a causality check: no row that ends before the earliest changed instant differs. |
| C3 | R-EN-11 | row id from content with clock and order (the clause merged into R-EN-11 from R-EN-17), against event id from the source play id (R-EN-11 itself) | One id table (cross_item.ids): events from the source play id; derived rows from the event that opened them; no id holds a clock or an ordinal. |
| C4 | R-MD-35, R-MD-17, R-MD-28, R-MD-02 | team-neutral storage, against rows that land in columns named for one programme | state_frame and state_second are grains of the query layer and are neutral; relative columns exist only in focus views (DD-TN-2). |
| C5 | R-MD-35, R-MK-14 | state stored home / away, against prices stored per team and never home / away | Rule X-5: wide state is home / away, long tables are by team_id, games is the one mapping. |
| C6 | R-SY-13, R-SY-18 | order inside a second from the source id, against the canonical rule | The canonical rule ORD-03 fixes order_index (order_source = canonical_rule); the source position is kept as source_order_index. |
| C7 | R-EN-18 | R-EN-18 holds a Shall for a view per grain and, merged in from R-EN-13, a Shall timing test (the 10 most common queries in under 5 s over two games on a laptop). Until 0.1.1 this pack moved the timing to a Should row with another measure and did not say so. | The timing clause stays a Shall test of R-EN-18 with its own measure: ten named queries over two games (query_layer.schemas.common_queries, ACC-DP-QL-15). N-EN-32 adds a Should on top of it: a call over one season of one team and the opening of a session over all held games. |
| C8 | R-EN-07 | three layouts in the repo (R-EN-07, the storage line of the table specs, the K09 harness) | R-EN-07 is the layout (cross_item.layout); the prototypes write it. |
| C9 | R-DQ-12 | older public pages carry real game ids; this baseline allows codes only | Codes for everything new; the older pages are an open question for Aldemir (open_questions OQ-DP-X-1). |
| C10 | R-DQ-04, R-EN-19 | lineage resolves in at most 5 hops, against a stage graph that is 7 stages deep | Not resolved by this pack: measured 5 hops by manifest for every table a snapshot binds, 6 for change sets and stat corrections, up to 8 by row. ACC-DP-LN-10 stays failed until OQ-DP-LN-3 is answered (recommended: 5 for snapshot tables, one more for corrections, the row chain bounded by the graph depth). |
| C11 | R-SY-20, R-EN-19 | a possession row stores the score at its start, so a 1-point fix marks every later possession changed (49 % of the rows), against re-score only what the change touches | Stored, as a carried column (DD-LN-13): its lineage is the earlier rows, and a stage that does not read it declares a slice without it. The cost is rows marked changed, not time (a clean build of a game takes a median of 0.33 s). |
| C12 | R-MD-35, R-FD-13 | the test of R-MD-35 (0 untyped transitions, 0 segment breaks) passes a game whose every row is credited to one team | The machine gate proves the machine; the game gate (N-DQ-19) proves the game: both sides present, final score equal, breaks under their caps. P03 passes the first and fails the second. |
| C13 | R-EN-18, R-DS-05 | every stat by its metric-registry id, against 14 of 70 bound ids that hold more than one value | The entry point takes a variant (DD-QL-7); the first variant is the default; the log and the answer name it. The registry owner is asked to declare the values of an id (OQ-DP-QL-4). |
| C14 | R-EN-19, R-EN-09 | lineage from an output row to its inputs through the manifest, against a partition that a skipped stage shares between two snapshots | Lineage is resolved inside a snapshot (DD-LN-9, rule X-12): 363 of 363 rows of 78 shared partitions resolve to a different pull in each snapshot. |
| C16 | R-EN-25, R-EN-18, R-EN-19, R-SY-20 | the first build is the 43 + 4 tables of D04 and other specs stay proposed until a requirement needs them, against 15 new tables in this change set | Three of the fifteen are on the D04 list by name (pbp_versions, stat_corrections, stage_outputs). The other twelve stay proposed; each names the Priority row that needs it (requirements of the table in the change set). Whether the first-build list grows by them is the requirements session's call (OQ-DP-X-4). stat_corrections keeps its D04 name with another content: served metric values that moved, not raw box cells (R-SY-20 in pbp_versions.requirements says why). |
| C17 | R-EN-23, R-EN-18 | the query layer stays private and exports are aggregates, against a public repo that holds its SQL and its results | No clash once said: the SQL text and the bindings are public; the lake, every partition and every answer row are under the private root (dplib.ensure_private refuses a path inside the repo); a results file holds aggregates and game codes only (rule X-10, dplib.assert_public_safe). |
| C15 | R-IV-15 | possessions of the two sides differ by at most 1 per half, against 12 of 36 games that exceed it | Not resolved by this pack: ACC-DP-TN-4 stays failed. 42 of the 53 repeats are typing faults of ours with a proposal (SP-4, SP-5, SP-6); a new fold after OQ-DP-TN-5 shows whether the rule then holds. |

### 3.8 Conventions

- **Sides.** home, away, none. "Focus" is a parameter of a view, never a stored value. MSU appears in this pack only as the name of the project and in the old column names of the audit.
- **Game codes.** P01..P37 name the held games in public text. The code -> game rule is dplib.discover_games (order of the private files); no real game id, team name or play text is written in this repo.
- **Grains.** `frame`, `second`, `event`, `possession`, `chance`, `lineup_stint`, `player_game`, `team_game`, `game`, `player_season`, `team_season`
- **Passes.** pbp_only is the only pass of the prototypes. Every key below holds the pass, so video passes can sit next to it later.
- **Units.** seconds (s), deciseconds of game clock (ds) where config/state_machine.yaml uses them, bytes, rows, share 0-1. No feet.
- **Time.** Record time (when we knew) and game time (when it happened) are separate axes. Record time is UTC with microseconds; game time is (period, seconds remaining, order inside the second).
- **A value that cannot be computed.** A value that cannot be computed is null with a status that says why (undefined, no_data, not_bound); it is never 0 and never dropped.
- **Requirement rows.** The format of the live requirements: id, tier (Shall or Should), requirement, product, unit, exceptions, test. Added here: kind (sharpens a live id, splits one, or new), test_data (the sample the test runs on) and acceptance (the ACC-DP rows that make the test runnable).
- **Requirement ids.** Ids are those of the live requirements as checked against checked_against. A row that sharpens a live row keeps its id (kind: sharpens). A proposed row is N-&lt;FAM>-nn, numbered on from the highest live number of its family (live_max), so it shares a number with no live row and cannot be mistaken for the old N-MD-01.. names. A row the live text has merged into another (merged_rows) is never rewritten, split or served under its old id: its clause is sharpened inside the row it was merged into. The lint enforces all three (dplib.\_check_live_ids). The requirements session assigns the final ids. Checked against: rev 759 of the live requirements (the keeper pass of 11 Nov 2026 applied; private working copy read on 2 Dec 2026). Until 0.1.1 the pack was written against rev 563. Highest live number per family: MD 35, EN 26, SY 21, DQ 18, FD 19, RR 10, AS 12. Merged live rows this pack touches: R-SY-12 into R-SY-20; R-EN-17 into R-EN-11; R-EN-13 into R-EN-18; R-MD-22 into R-MD-35; R-MD-25 into R-MD-17; R-FD-19 into R-DS-05. N-EN-22..30 are now N-EN-27..35 and N-SY-21..25 are now N-SY-22..26 (rev 759 holds R-EN-23 to R-EN-26 and R-SY-21 with other meanings). The row written as R-SY-12 is now N-SY-27 (it splits R-SY-20); the row written as R-EN-17 now sharpens R-EN-11.

| Acceptance status | Means |
|---|---|
| `met` | The test ran; results names the file (and key) that holds the number. |
| `failed` | The test ran and missed the threshold; results names the file, failure_note says what was found. Never hidden. |
| `pending_prototype` | The prototype that runs the test is not run yet; results names the file and key it will write. dplib --check --final treats it as a problem. |
| `not_yet_testable` | The test needs data we do not hold; reason says what. Never reported as met (R-RR-02). |

Every evidence string starts with one of these tags and a colon. The lint rejects any other start.

| Evidence tag | Means |
|---|---|
| `measured` | on our own data; names the result file (a research number of 11 Nov names the private research file and the prototype result that will replace it) |
| `assumed` | not measured; says why this value and which measurement will replace it |
| `rule` | a rule of the 2026-27 rules book or of the source's interface |
| `decision` | a recorded decision (K01-K29, D01-D45, an owner answer) |
| `requirement` | a live-requirement id |
| `config` | mirrors a value of another config file of the repo |
| `definition` | true by construction (a rule of this pack, an identity) |
| `published` | an outside source with a citation |

## 4. Item 1. Team-neutral storage

**The ask.** Home / away storage so the system runs for ANY D-I game (Aldemir, 19 Oct; D06 option A "home/away storage, MSU views").

- **Now exact.** One rule for sides: home / away in wide state columns, team_id in long tables, the game row as the only place a side meets a team. The audit of 107 table specs with one disposition for each of 74 flagged columns. A game gate that gives every game a status. Focus views that take the team as a parameter. A class for every break.
- **Proved.** 0 cells differ between the fold of a mirrored game and the mirror of the fold, in 37 of 37 games; the fold ran on all 37 with 0 untyped transitions and 0 segment breaks.
- **Open.** No game between two other teams is held (ACC-DP-TN-9). The possession balance fails in 12 of 36 games until the state-machine proposals are applied (ACC-DP-TN-4, OQ-DP-TN-5). The caps of the gate were set after seeing the held games, so only made-up games show that it rejects (OQ-DP-TN-7).
- **Live rows sharpened or split:** R-MD-35.

### 4.1 Requirement rows

In the format of the live requirements, ready to paste. The last column is the inbox reference.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
|---|---|---|---|---|---|---|---|
| R-MD-35 | Shall | **Priority.** Every stored table names a side as home or away (wide state columns, side enums) or by team_id (long tables). No stored column, enum value, default or constant refers to one programme or to "us". games.home_team_id and games.away_team_id are the only place a side meets a team. | every stored table of schema/tables and of schema/platform_changes.yaml | n/a | A column relative to the row's own team (opponent\_\*, own\_\*) may stay when the row carries team_id and its definition says "relative to the row's team". Raw scorebug readings are left / right until joined to the bug template of the game. | The audit ALG-TN-1 flags 0 columns without a disposition, and nothing this pack adds is flagged. This replaces the live test of R-MD-35; each clause of the live test is carried by another row. The fold on a game the focus programme does not play, with 0 untyped transitions and 0 segment breaks: N-MD-36 (ACC-DP-TN-2, ACC-DP-TN-9). 0 nulls in team-relative state: N-MD-36, as 0 rows of a side-credited play type without a side (ACC-DP-TN-2). The derived relative fields equal to the neutral ones on 100 % of rows: N-MD-38 (ACC-DP-TN-6). | 013 (sharpens R-MD-35) |
| N-MD-36 | Shall | The pbp_only fold takes one game record and one play-by-play version and nothing else: no team name, no team-id constant, no focus team. It types every row (0 untyped transitions), leaves no segment break, rebuilds the walk's state from its segments, and gives the same ids on a second run and with both team names replaced by codes. Every row of a play type that is credited to a team carries a side: none is left to official stoppages, period and game ends and the opening jump-ball row. | state_transitions and state_segments per game and state_version | count | A game that fails the game gate (N-DQ-19) is still folded and reported; it is kept out of every product. | On every held game: TRN-01 = 0, SEG-01..04 = 0, 0 cells differ between the view from segments and the walk, 0 rows of a side-credited play type without a side (the clause "0 nulls in team-relative state" of the live R-MD-35), the same transitions and segments on a second run and with names replaced by codes. On a game in which the focus programme does not play: the same. | 013 (splits R-MD-35) |
| N-MD-37 | Shall | The stored state has no preferred side. Folding a game with home and away swapped in the input gives the mirror image of every stored row (ALG-TN-3). A transition keeps its id. A segment id holds the dimension name, so it is computed again after the swap. | the mirror test, per game | count | none. A game whose labels are broken fails the gate first and is reported as such, not excused. | fold(mirror(x)) = mirror(fold(x)) on every held game that passes the game gate: 0 transitions and 0 segments differ, and the break counters of the two folds are equal. | 013 (new) |
| N-MD-38 | Shall | Team-relative values exist only in views. A team-keyed view has one row per (game, team_id) with the other team's values in opp\_ columns. A focus view takes focus_team_id as a required parameter with no default and shows \*\_focus and \*\_other columns, margin_focus, ball_focus and site_focus. MSU is one value of that parameter, supplied by the product that asks. A focus view of the fold (focus_possession, focus_second) is a product: it gives no row of a game that failed the game gate. | views v_team_game, focus_game, focus_second, focus_possession | n/a | A game the focus team does not play gives no rows, not nulls. focus_game shows the game row and the final score of the game record, which the gate does not judge, so it keeps its row for a game that failed the gate when the team has an official box. | For both teams of every held game: score_focus + score_other = home_score + away_score on every row; the focus view of team A equals the focus view of team B with focus and other swapped; the focus view of one team is cell-identical on the game and on its mirror, except side_focus and site_focus, which follow the listing (home and away exchanged, neutral stays); a call without focus_team_id is refused; the SQL of the query layer holds 0 team-id literals. | 013 (splits R-MD-35) |
| N-DQ-19 | Shall | A game enters products only when the game gate passes (ALG-TN-4): a game record exists, both sides are present in the rows, every period is covered by rows and no stretch of the game clock longer than gate_max_clock_gap_s is without one, the final score equals the game record, in every period the points on the scoring rows of each side equal the rise of that side's score, the machine gate holds, and the counted breaks of every class are under their cap (pbp_status ok or ok_with_gaps). The gate writes one game_gate_results row; v_game serves pbp_status and lineup_status from it, and the stored games row is not written by the gate (rule X-15). A failed game is listed with its numbers, kept, and left out of every aggregate and every focus view. | game_gate_results per game and state_version; v_game.pbp_status, v_game.lineup_status | count; share | Lineup-grain metrics also need lineup_status = ok; every other grain needs only pbp_status in (ok, ok_with_gaps). A game record that is not final (a schedule pull) fails the score check and is reported as broken_score, never repaired. A game no games file names is missing_record: listed, not folded, never a crash. Two equal baskets exchanged between the sides inside one period keep every sum of the gate; only the official box shows that (ACC-DP-QL-14). | Every held game has a status. The game whose rows carry one team only (P03) is broken_attribution. Every break of every game has a class (rule X-8); every spec_fault kind names a written proposal. Made-up games that must fail do fail, each with its status: a period removed, the middle of a half removed, the end of the game removed (broken_coverage); made baskets moved to the other side with the running score untouched (broken_attribution); a record that is not final (broken_score); no record (missing_record). | 013 (new) |
| N-FD-20 | Shall | games records which team is listed home, where the listing comes from (games.home_away_source) and whether the site is neutral. At a neutral site "home" is the home-listed team of the source of record. No metric reads a side as a venue effect: venue effects read site in (home, away, neutral), which the team-keyed view derives. | games.home_away_source; site in v_team_game and v_player_game | n/a | When two sources list the sides differently the source of record wins and the disagreement is a logged discrepancy, not a second row. | Every held neutral-site game gives site = neutral on both team rows; every other game gives one home and one away row. | 013 (new) |
| N-SY-22 | Shall | An on-floor player is given a side through team ids, never through a team name and never by default (ALG-TN-2). A label that maps to neither side is break LIN-01 and the player is left out of both lineups. | lineup_home and lineup_away segments; break counter LIN-01 | count | none | On the held games: LIN-01 counted per game; 0 players placed on a side by default; after the rule the mirror test of N-MD-37 holds on every gate-passing game. | 013 (new) |

| Row | Test data | Acceptance rows |
|---|---|---|
| R-MD-35 | schema/tables (107 specs, 3,002 columns since the owner's commit of 2 Dec dropped three columns of players and rosters; 3,005 before), schema/platform_changes.yaml | ACC-DP-TN-1 (met) |
| N-MD-36 | 37 held games (P01..P37); the non-focus game needs new pulls (OQ-DP-TN-1) | ACC-DP-TN-2 (met), ACC-DP-TN-3 (met), ACC-DP-TN-9 (not yet testable) |
| N-MD-37 | 37 held games | ACC-DP-TN-5 (met) |
| N-MD-38 | 37 held games, both teams as focus (74 focus views) | ACC-DP-TN-6 (met), ACC-DP-QL-9 (met) |
| N-DQ-19 | 37 held games; six made-up failing games (tests/platform/test_team_neutral.py). No held game fails for coverage, score or credit, so those three steps are tested on made-up games only. | ACC-DP-TN-4 (**failed**), ACC-DP-TN-7 (met), ACC-DP-TN-8 (met) |
| N-FD-20 | 37 held games, 8 of them at a neutral site | ACC-DP-TN-10 (met) |
| N-SY-22 | 37 held games (one has 4,040 on-floor entries whose label no row of the pull carries) | ACC-DP-TN-5 (met), ACC-DP-TN-7 (met) |

### 4.2 Design decisions

| Decision | Question | Choice | Why |
|---|---|---|---|
| DD-TN-1 | How does a stored table name the two teams of a game? | Wide state columns \_home / \_away, side enums home / away / none, long tables by team_id, games as the one mapping. | It is what the fold already emits (37 of 37 games give the same result with team names replaced by codes) and it is what the source gives. |
| DD-TN-2 | Where may a team-relative value appear, and how is the team chosen? | Only in focus views that take focus_team_id as a required parameter; no default anywhere in the platform. | One set of SQL serves MSU, a scouted opponent and any D-I team; forgetting the parameter is an error, not a wrong number. |
| DD-TN-3 | Whose "home" is stored at a neutral site? | The home-listed team of the source of record, with games.home_away_source and games.neutral_site; venue effects read site. | The rows of the source already carry the listing; the only danger is reading side as venue, and site removes it. |
| DD-TN-4 | What decides that a folded game may be used? | The machine gate (0 untyped, 0 segment breaks, view = walk) and a game gate (both sides present, final score, possession balance, break caps). | One cheap check per game stops a broken game from passing; R-SY-06 already asks that broken games are listed and skipped. |
| DD-TN-5 | How is an on-floor entry given a side when the source gives only a team name? | Build {label -> side} from the rows of the same pull that carry both a team label and a home flag; unknown label = break LIN-01, player left out. | Symmetric by construction and it needs no table we do not have. |
| DD-TN-6 | May a long table hold both side and team_id? | A stored table holds the form its writer knows (the fold knows sides; a box knows team ids). The grain view shows both through games. | Rule X-5. The exceptions are the fold-derived box tables, which need team_id as a key: there side is a checked convenience column (invariant in ALG-TN-5). |

<details><summary><b>Options not taken (12), each with the reason</b></summary>

| Decision | Option | Why not |
|---|---|---|
| DD-TN-1 | team_a / team_b ordered by team id (the "lands in" text of R-MD-22). | A third naming next to the home / away of the source and of config/state_machine.yaml; needs its own mapping and flips nothing useful. |
| DD-TN-1 | No wide state: every state value one row per team. | The 32 dimensions of the state machine are already wide; score_home and score_away change together on one transition and would become two rows that can disagree. |
| DD-TN-1 | Keep columns named for one programme in state_frame and state_second because they are "derived" (R-MD-22 as written). | These two are grains of the query layer: every metric reads them. 59 columns in 16 tables and 101 metrics would stay tied to one team. |
| DD-TN-2 | Views hard-wired to one programme (\*\_msu), as R-MD-35 says ("MSU views are derived"). | An opponent packet or any other D-I team needs a second set of views; the hard-wired id is a constant the audit would have to excuse. |
| DD-TN-2 | A focus view with a default team read from config. | A default leaks into every run for another team without an error. A product passes its focus on purpose. |
| DD-TN-3 | The lower team id is home at a neutral site. | Differs from every feed: home and away scores of the source rows would have to be flipped on ingest, a new place for errors. |
| DD-TN-3 | No home at a neutral site (side_a / side_b only there). | Two schemas for one table; 8 of our 37 games are neutral-site. |
| DD-TN-4 | The test of R-MD-35 as written: 0 untyped transitions and 0 segment breaks. | Measured: the game with one team on every row passes it with 0 and 0. The two numbers test the machine, not the game. |
| DD-TN-4 | Fix broken games by hand before folding. | A hand fix is a correction without a source; a broken game is quarantined and pulled again (OQ-DP-PV-1). |
| DD-TN-5 | Compare with the home team's name of the game record; everything else is away (the K09 harness today). | The only side asymmetry found: 1 of 37 games fails the mirror test through it, and a name join breaks R-FD-02. |
| DD-TN-5 | Resolve names through the id crosswalk (R-FD-19). | Right for production, but the crosswalk is not built; the label map needs nothing outside the pull. |
| DD-TN-6 | Every table stores side and team_id. | Two stored forms of one fact can disagree after a correction of the game record. |

</details>

### 4.3 Schemas

| Table | Change | Grain and key | Columns (all of a new table; those this item names of an existing one) | Why, or note |
|---|---|---|---|---|
| `games` | changed | as `schema/tables` | `home_team_id`, `away_team_id`, `neutral_site`, `home_away_source` | one column added (home_away_source); game_type takes a neutral enum. The two gate statuses are columns of v_game, not of the stored table (rule X-15) |
| `state_frame` | changed | as `schema/tables` | `score_home`, `score_away`, `margin_home`, `team_fouls_home`, `team_fouls_away`, `bonus_home`, `bonus_away`, `timeouts_left_home`, `timeouts_left_away`, `lineup_home`, `lineup_away` | 16 renames, 3 enum changes, margin and players_on_floor redefined |
| `state_second` | changed | as `schema/tables` | `score_home`, `score_away`, `margin_home`, `share_home_ball`, `share_away_ball`, `run_home_2min`, `run_away_2min` | 16 renames, 2 enum changes |
| `game_gate_results` | new | one row per game, pass and state version (the numbers behind v_game.pbp_status)<br>key: `game_id`, `pass`, `state_version` | `game_id`, `pass`, `state_version`, `untyped_transitions`, `segment_breaks`, `view_cells_differ`, `minority_side_share`, `periods_missing`, `clock_gap_max_s`, `final_score_equal`, `points_credited_equal`, `possession_diff_max`, `breaks_spec_fault`, `breaks_source_gap`, `breaks_label_fault`, `breaks_lineup`, `breaks_unclassified`, `unknown_floor_labels`, `pbp_status`, `lineup_status` | The numbers behind v_game.pbp_status and v_game.lineup_status. The machine gate alone passes a game whose every row is credited to one team (measured on P03); the query layer filters on this table. |
| `state_transitions` | kept | as `schema/tables` | `team`, `changes`, `source_event_id` | already side-valued (home, away, none) |
| `state_segments` | kept | as `schema/tables` | `dimension`, `dim_key`, `value` | the 32 dimensions are already home / away |

| View | Layer | Grain | Reads | Columns this item names | Why |
|---|---|---|---|---|---|
| `v_team_game` | team_keyed | team_game | `team_box`, `team_game_pbp`, `events`, `v_game` | `game_id`, `team_id`, `side`, `site`, `opp_team_id`, `points`, `opp_points` | The team-game grain: two rows per game, each with its own numbers and the other team's. It is where a side becomes a team, so no metric needs a focus team. |
| `focus_game` | focus | game | `v_team_game`, `v_game` | `game_id`, `focus_team_id`, `other_team_id`, `side_focus`, `site_focus`, `score_focus`, `score_other`, `margin_focus`, `win_focus` | The game seen from one team: its score, the other score, the margin and the site. The team is a required parameter and has no default. |
| `focus_second` | focus | second | `v_second`, `v_game` | `score_focus`, `score_other`, `margin_focus`, `ball_focus` | The state of a second seen from one team. The only place where score, fouls, bonus and timeouts are relative to a team. |
| `focus_possession` | focus | possession | `v_possession`, `v_game` | `possession_key`, `ball_focus`, `points` | A possession seen from one team: whether that team has the ball, and the margin at the start from its side. A focus view of the fold is a product: it gives no row of a game that failed the game gate (rule X-16). |

Types, null rules and the definition of every column: `schema/platform_changes.yaml` (proposed, not applied).

schema/platform_changes.yaml team_neutral: 74 flagged columns = 59 changed, 7 kept as relative to the row's team, 8 false hits; plus 14 renames the token scan cannot see, six definition fixes, schema/global_metadata.yaml and the 25 metric inputs.

### 4.4 Algorithms

Exact, numbered steps. Open one to read it.

<details><summary><b>ALG-TN-1. The audit of schema/tables for team-relative columns (5 steps)</b></summary>

1. Read every table spec of schema/tables in both YAML dialects (a column list with name, or a column map).
2. Split each column name on underscores. Flag kind name when a token is one of: msu, opp, opponent, opponents, our, their, focus, own, us, them, foe, spartan, spartans.
3. Flag kind enum when a value of the column's enum, split the same way, holds one of those tokens.
4. Each flagged column gets exactly one disposition in schema/platform_changes.yaml: rename (to), enum (values_map), drop, keep (row_relative: true) or false_hit, each with a why.
5. Fail when a flagged column has no disposition, when a disposition names a column the scan no longer flags, when a new name or value still holds a token, or when anything the pack adds (new table, added column, view column) holds one outside its allowed layer: opp\_ and own\_ only in team-keyed and focus views, \_focus and \_other only in focus views.

</details>

<details><summary><b>ALG-TN-2. Side of a play row and of an on-floor entry (6 steps)</b></summary>

1. Side of a row = home when its home flag is true, away when false, none when null. No team name is read.
2. Build the label map of the pull: for every row with a non-null home flag and a non-null team label, map label -> side. A label that maps to both sides makes the whole map invalid (pbp_status = broken_attribution).
3. An on-floor entry goes to the side its label maps to. A label outside the map: count break LIN-01 and leave the player out of both lineups.
4. lineup_home and lineup_away are the player ids of each side, sorted as strings, joined with "\|".
5. Nothing in steps 1-4 reads the game record's team names or any constant.
6. The rows handed to the fold carry, as their id, the event id built from the source's own play id (cross_item.ids), so a transition names its trigger by an id that a new pull keeps.

</details>

<details><summary><b>ALG-TN-3. The mirror operator and the mirror test (5 steps)</b></summary>

1. mirror(input): in the game record swap the home and away team fields and the home and away points; in every play row negate a non-null home flag and swap the home and away scores. Team labels, team ids and player ids are not touched.
2. mirror(output): in every transition swap home and away in team, in every key of changes that ends in \_home or \_away, and in every value that is the word home or away; in every segment the same on dimension and value, and the segment id is computed again from the mirrored dimension (a transition id holds no side and stays). Re-sort by primary key.
3. Fold the game as is and fold mirror(input) with the same config. Compute ids by cross_item.ids (no side is inside a transition id).
4. Pass when the transitions of the second fold equal mirror(output) of the first on every column, ids included, the same holds for the segments, and the break counters of the two folds are equal. Report the count of differing cells per game and dimension.
5. Focus check: for each team T of the game build focus_game, focus_possession and focus_second on both folds; pass when every cell is equal, except side_focus and site_focus, which must come out exchanged (home for away; neutral stays).

</details>

<details><summary><b>ALG-TN-4. The game gate (9 steps)</b></summary>

1. Machine gate: TRN-01 breaks = 0, TRN-02 breaks = 0, SEG-01..04 breaks = 0, 0 cells differ between the state rebuilt from segments and the walk. More misses than gate_max_spec_fault_breaks: the stored state itself is not trusted, pbp_status = too_many_gaps after steps 2 to 5, and nothing of the game is used.
2. Sides: minority_side_share = rows of the less frequent side / rows with a side. Below gate_min_minority_side_share, or an invalid label map (ALG-TN-2 step 2): pbp_status = broken_attribution; stop.
3. Coverage: every period from 1 to the last period a row names, and at least the two halves, has rows. In each period the game clock runs from the full period length to 0; the longest stretch without a row is measured (before the first row, between two rows next to each other on the clock, after the last row; a period without rows counts as one stretch of its whole length). A period without rows, or a stretch above gate_max_clock_gap_s: pbp_status = broken_coverage; stop. The running score on the last row cannot show this: rows that are gone leave it intact.
4. Score: score_home and score_away at the last transition equal the game record. Else pbp_status = broken_score; stop.
5. Credit: per period, the score values of the scoring rows of each side add up to the rise of that side's running score over the period (the largest score a row of the period shows), and over the game to that side's score in the game record. Else pbp_status = broken_attribution; stop. The check is per period and not per row: the pull writes the running score a row late in 0 to 5 places a game, so a per-row rule would fail every game. What it cannot see: two baskets of equal value exchanged between the sides inside one period.
6. Classify every break by ALG-TN-6 and count by class. Lineup breaks (gap lineup_mismatch or lineup_seed) and LIN-01 entries are counted apart, in breaks_lineup and unknown_floor_labels.
7. Possession rule: the possession counts of the two sides differ by at most gate_possession_diff_max in every period group, counted from the state (every rise of possession_seq, by the side in possession after it). pbp_status = ok when the machine gate passed, spec_fault + source_gap + label_fault = 0 and the possession rule holds. ok_with_gaps when the machine gate passed and spec_fault + source_gap + label_fault &lt;= gate_max_source_gap_breaks (a missed possession rule is one more counted break). too_many_gaps otherwise. missing when the game has no play-by-play at all. missing_record when no games file names the game: it has no final score to check and no team ids, so it is listed with that status and not folded. A typing fault of ours counts like a gap of the source: both are one wrong stretch of one game. Who must fix it is the class, not the status.
8. lineup_status = ok when lineup breaks &lt;= gate_max_lineup_breaks and LIN-01 = 0; unreliable otherwise; missing when no row has an on-floor list.
9. Write one game_gate_results row. v_game serves pbp_status and lineup_status from the row of the current state_version; nothing is written back into the stored games row (rule X-15).

</details>

<details><summary><b>ALG-TN-5. Team-keyed and focus views (6 steps)</b></summary>

1. v_game is the wide neutral row: home_team_id, away_team_id, home_score, away_score, neutral_site.
2. v_team_game = two rows per game: (team_id = home_team_id, side = home, opp_team_id = away_team_id) and the reverse. site = neutral when neutral_site, else side. Every stat x of the own row is x; the same stat of the other row is opp_x.
3. focus_game(focus_team_id) = the v_team_game row whose team_id equals the parameter: score_focus = points, score_other = opp_points, margin_focus = points - opp_points, side_focus = side, site_focus = site, other_team_id = opp_team_id. No row when the team does not play.
4. focus_second and focus_possession map every \_home / \_away pair through side_focus: x_focus = x_home when side_focus = home else x_away; x_other the reverse. ball_focus = focus when the possession side equals side_focus, other when it is the other side, none when none. A game that failed the game gate gives no row in either: a focus view is a product (DD-QL-8, rule X-16). Until state_second is built, focus_second is served on the sparse second grain: one row per game-clock instant that holds a transition.
5. Invariant checked by the prototype: every play row that carries a home flag and a team id carries the team id of that side in the game row (0 rows differ). The query layer checks the same on its fold-derived box rows.
6. The neutral possession row behind focus_possession: opened by the transition that raises possession_seq with a side in possession, closed by the next one or where possession_team falls to none. The score change a transition carries belongs to the possession open before it. Points are kept per side (home, away), so the points of all possessions of a game add up to the final score (0 games differ).

</details>

<details><summary><b>ALG-TN-6. Classifying a break (7 steps)</b></summary>

1. A break kind is the text of the break counter as the fold writes it, with the transition and the flow state it names (for example "TRN-03 T12 from S2"), and the context suffix of step 5 where one applies. The transition and the state stay in the kind: they tell the cause.
2. spec_fault: TRN-01, TRN-02, SEG-01..04, and any kind for which a legal sequence of events under the rules book exists, with every row present in the pull, that the machine does not type.
3. label_fault: the rows are there but a team or player label is wrong (LIN-01, an event credited to the side that cannot have made it while the other side's matching event is present).
4. source_gap, by kind: missing_dead_ball (a substitution during live play), missing_change_of_control (a shot, rebound or turnover by the side without the ball), missing_foul_or_shot (a rebound with no shot row before it), duplicate_rebound (two rebound rows for one miss), row_order (rows of one second in an order no rule can repair), lineup_mismatch (on-floor list against substitution rows, or not five players), timeout_count (timeouts left below zero), other.
5. A kind is classed once, in team_neutral.break_classes, by one of three methods: read (up to break_review_sample_n instances read against the rows around them), measured (a count over every instance, or the breaks that a proposal tried on the input rows removes), family (classed with its family, with the reason). A kind that reading shows to be mixed is split by a context rule that reads only the rows around the break; each part is a kind of its own. Context rules of 0.1.0: in the opening possession of a period; pull without free-throw numbers; foul and free throws on two clock readings (at most trip_clock_max_s apart); at a free-throw trip; timeout row of the same instant listed after the substitutions; lineup seeded from a first row without five and five. A kind that stays mixed after the rules is classed by its majority and says so. A kind outside the table is unclassified, and unclassified counts as a failed test.
6. Every spec_fault kind names a proposal with the fault and the fix (team_neutral.proposals; schema/platform_changes.yaml once its owner takes them over). A proposal that can be tried on the input rows is tried, and the breaks before and after go to the results file. The stored state is always folded without it.
7. Two checks the harness does not make are counted as breaks: POS-01 (points scored while no possession is open) and POS-02 (two possessions in a row for one side inside a period).

</details>

### 4.5 Parameters

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `gate_min_minority_side_share` | 0.25 | share | Two teams share the rows of a game roughly evenly; a side with under a quarter of the side-credited rows is a labelling fault, not a blowout. | measured: results/platform_test/team_neutral.json#gate.measured - the one-sided game (P03) has share 0.00; the smallest share among the other 36 games is 0.389, the median 0.470 |
| `gate_possession_diff_max` | 1 | count | Possessions alternate, so two sides differ by at most one per period group. A larger difference is a change of control the fold missed; it adds one counted break and never blocks a game by itself. | requirement: R-IV-15; measured: results/platform_test/team_neutral.json#totals.game_facts - 12 of 36 games exceed it (largest 3). The research count of 0 came from a count that skips a possession opened for the side already in possession (HP-7) |
| `gate_max_spec_fault_breaks` | 0 | count per game | Scope: breaks of the machine gate (TRN-01, TRN-02, SEG-01..04, a view cell that differs). One of these means the stored state cannot be trusted. Typing faults of ours are counted with the gaps (ALG-TN-4 step 7): with a cap of 0 on those, 3 of 36 games would pass. | measured: results/platform_test/team_neutral.json#totals.machine_gate - 0 machine-gate breaks in 37 games; results/platform_test/team_neutral.json#gate.measured - 33 of 36 games hold at least one typing fault of ours (1 to 21 per game) |
| `gate_max_source_gap_breaks` | 50 | count per game | Cap on spec_fault + source_gap + label_fault breaks of one game, lineup breaks apart. The largest of the 36 two-sided games is 31, the next 24; the one-sided game has 187. 50 sits between with room on both sides. Fitted: the cap was set after seeing these games, so no held two-sided game can fail it and it says nothing about games not yet held (OQ-DP-TN-7). | measured: results/platform_test/team_neutral.json#gate.measured - counted breaks per game: median 9.5, largest 31 (36 games); replaced by the 99th percentile once more games are held |
| `gate_max_lineup_breaks` | 60 | count per game | Two games have 245 and 243 lineup breaks (a 9-player first row, HP-6); the next largest two-sided game has 24. Fitted to the held games, as gate_max_source_gap_breaks (OQ-DP-TN-7). | measured: results/platform_test/team_neutral.json#gate.measured.lineup_breaks_sorted - 28 games with 0, then 1, 4, 8, 13, 16, 24, 47 (the one-sided game), 243, 245 |
| `gate_max_clock_gap_s` | 120 | s of game clock | The longest stretch of game clock a pull may leave without a row: before the first row of a period, between two rows, after the last row. A shot clock is 30 s, so 120 s is four of them with no shot, rebound, foul, turnover or whistle written down. The largest stretch in the 37 held games is 43 s. The cap was set after seeing those games: it is fitted to them and no held game tests it from above (the made-up games of tests/platform/test_team_neutral.py do). | measured: results/platform_test/team_neutral.json#gate.measured.clock_gap_max_s - largest stretch per game: median 34 s, largest 43 s over 37 games; every period of every game starts at its full clock and ends at 0. assumed: 120 is not derived from these numbers; replaced by a percentile once games of other teams are held (OQ-DP-TN-1) |
| `trip_clock_max_s` | 3 | s | The widest gap read between a foul and its free throws, or between two free throws of one trip, in the pull. Wider than this another play fits between them. | measured: results/platform_test/team_neutral.json#proposals.SP-5 - 29 breaks carry the context "foul and free throws on two clock readings" at a gap of 1 to 3 s and all 29 go when the trip is put on one clock; 2 trips read at a gap of 6 s stay unpaired |
| `lineup_resync_instants` | 3 | instants | One instant can be a row listed late; three in a row with five and five on the floor is a lineup the substitution rows lost. | assumed: not measured. The four held games with a stretch of differences have stretches of 1, 11, 16 and 21 instants (results/platform_test/team_neutral.json#breaks.kinds), so 3 would re-sync three of them. Set by a test when HP-6 is built. |
| `break_review_sample_n` | 20 | instances per break kind | Enough rows to see whether a kind is one cause or several. 20 showed five kinds to be mixed; those were split by context rules and not read deeper. | measured: results/platform_test/team_neutral.json#breaks - 42 kinds after the split: 33 read (172 instances), 8 classed by a count over every instance or by a tried proposal, 1 with its family |

### 4.6 What the prototype measured

| Check | Result |
|---|---|
| Games folded (pass `pbp_only`) | 37: 17,798 play rows, 19,226 transitions (3,464 inferred), 74,137 segments; 8 at a neutral site, 2 with extra periods |
| Machine gate | 0 untyped transitions, 0 outside the listed dimensions, 0 segment breaks, 0 of 601,863 view cells differ; 37 of 37 games pass |
| Repeatable | 37 of 37 games equal on a second run; 37 of 37 equal with every team label and team id replaced by a code |
| Final score | equal to the game record in 36 of 36 gate-checked games (37 of 37 over all); points of all possessions equal the final score in 36 of 36 |
| Possession balance | **12 of 36 games exceed a difference of 1** per period group (largest 3); 4,928 possessions counted from the state |
| Mirror test | fold(mirror(x)) = mirror(fold(x)) in 37 of 37 games (36 of 36 gate-passing), 0 cells differ, 0 players placed by default |
| The replaced name rule of the harness | 8 cells differ in P03; 4,040 on-floor entries placed by default |
| Focus views | 74 views (two per game): 0 of 263,072 cells differ between a game and its mirror; 0 between the two teams after the swap; 0 of 17,500 rows break the sum rule; 37 of 37 calls without a focus team refused |
| Game gate | 36 `ok_with_gaps`; 1 `broken_attribution` (P03 is `broken_attribution`). Lineup: 34 `ok`; 3 `unreliable` |
| Gate: coverage and credit | largest stretch of game clock without a row: median 34 s, largest 43 s (cap 120 s, set after seeing these games); 0 games with a period without rows; points credited to the side that scored them in 36 of 37 games (not in P03); 0 of 17,251 rows of a side-credited play type without a side; 0 games without a game record. No held game tests the caps from above: the rejecting cases are made-up games in the tests |
| Neutral site | 16 neutral team rows in 8 games; 29 home and 29 away rows in the others; the rule holds in 37 of 37 |
| Breaks | 5,224 in all: 4,040 `label_fault`, 836 `spec_fault`, 348 `source_gap`; 42 kinds, 0 unclassified, 0 spec-fault kinds without a proposal |
| Fold time | median 0.08 s per game, largest 0.16 s (wall time on the laptop; not compared by --check) |

Breaks by cause (every break is counted, classed and kept; rule X-8):

| Cause | Class | Breaks | Kinds | Proposal |
|---|---|---:|---:|---|
| `unknown_floor_label` | label_fault | 4,040 | 1 | HP-1 |
| `lineup_seed` | spec_fault | 547 | 2 | HP-6 |
| `missing_change_of_control` | source_gap | 213 | 5 | - |
| `free_throw_trip` | spec_fault | 118 | 11 | HP-5, SP-5 |
| `free_throw_text` | spec_fault | 74 | 1 | HP-5 |
| `lineup_mismatch` | source_gap | 54 | 2 | - |
| `missing_dead_ball` | source_gap | 53 | 1 | - |
| `free_throw_possession` | spec_fault | 48 | 1 | SP-6 |
| `opening_possession` | spec_fault | 39 | 8 | SP-4 |
| `duplicate_rebound` | source_gap | 13 | 4 | - |
| `row_order` | source_gap, spec_fault | 12 | 3 | SP-7 |
| `missing_foul_or_shot` | source_gap | 11 | 2 | - |
| `timeout_count` | source_gap | 2 | 1 | - |

State-machine and harness proposals tried on the input rows (breaks without lineup breaks, the games that pass step 2 of the gate):

| Proposal | Breaks before | Breaks after | Machine gate holds | Final score equal |
|---|---|---|---|---|
| HP-5 | 396 | 292 | 36 of 36 | 36 of 36 |
| SP-4 | - | - | - | not tried: needs a change of the typing itself |
| SP-5 | 396 | 337 | 36 of 36 | 36 of 36 |
| SP-7 | 396 | 386 | 36 of 36 | 36 of 36 |
| **all that could be tried** | 396 | 216 | 36 of 36 | 36 of 36 |

<details><summary><b>Per game (37 game codes)</b></summary>

| Game | Play rows | Transitions | Segments | Untyped | Segment breaks | View cells differ | Final score equal | Largest possession difference | Typing faults | Source gaps | Lineup breaks | Mirror cells differ | Play-by-play status | Lineup status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P01 | 470 | 507 | 1,932 | 0 | 0 | 0 | yes | 1 | 0 | 2 | 0 | 0 | `ok_with_gaps` | `ok` |
| P02 | 492 | 516 | 2,032 | 0 | 0 | 0 | yes | 2 | 2 | 5 | 0 | 0 | `ok_with_gaps` | `ok` |
| P03 | 404 | 485 | 1,893 | 0 | 0 | 0 | yes | 32 | 37 | 150 | 47 | 0 | `broken_attribution` | `unreliable` |
| P04 | 473 | 499 | 1,864 | 0 | 0 | 0 | yes | 2 | 19 | 5 | 1 | 0 | `ok_with_gaps` | `ok` |
| P05 | 455 | 481 | 1,869 | 0 | 0 | 0 | yes | 0 | 12 | 2 | 0 | 0 | `ok_with_gaps` | `ok` |
| P06 | 452 | 523 | 1,996 | 0 | 0 | 0 | yes | 3 | 14 | 6 | 4 | 0 | `ok_with_gaps` | `ok` |
| P07 | 509 | 553 | 2,096 | 0 | 0 | 0 | yes | 1 | 18 | 4 | 8 | 0 | `ok_with_gaps` | `ok` |
| P08 | 455 | 508 | 1,949 | 0 | 0 | 0 | yes | 0 | 12 | 1 | 0 | 0 | `ok_with_gaps` | `ok` |
| P09 | 483 | 514 | 2,022 | 0 | 0 | 0 | yes | 1 | 12 | 3 | 0 | 0 | `ok_with_gaps` | `ok` |
| P10 | 527 | 533 | 2,053 | 0 | 0 | 0 | yes | 3 | 16 | 5 | 0 | 0 | `ok_with_gaps` | `ok` |
| P11 | 510 | 525 | 2,071 | 0 | 0 | 0 | yes | 2 | 21 | 1 | 0 | 0 | `ok_with_gaps` | `ok` |
| P12 | 484 | 507 | 1,985 | 0 | 0 | 0 | yes | 1 | 8 | 0 | 0 | 0 | `ok_with_gaps` | `ok` |
| P13 | 497 | 532 | 2,034 | 0 | 0 | 0 | yes | 1 | 4 | 0 | 0 | 0 | `ok_with_gaps` | `ok` |
| P14 | 484 | 533 | 2,066 | 0 | 0 | 0 | yes | 2 | 3 | 3 | 0 | 0 | `ok_with_gaps` | `ok` |
| P15 | 628 | 666 | 2,533 | 0 | 0 | 0 | yes | 2 | 5 | 3 | 0 | 0 | `ok_with_gaps` | `ok` |
| P16 | 476 | 479 | 1,871 | 0 | 0 | 0 | yes | 1 | 2 | 3 | 24 | 0 | `ok_with_gaps` | `ok` |
| P17 | 497 | 505 | 1,943 | 0 | 0 | 0 | yes | 1 | 6 | 6 | 0 | 0 | `ok_with_gaps` | `ok` |
| P18 | 499 | 523 | 2,011 | 0 | 0 | 0 | yes | 1 | 6 | 4 | 0 | 0 | `ok_with_gaps` | `ok` |
| P19 | 454 | 500 | 1,992 | 0 | 0 | 0 | yes | 1 | 1 | 5 | 0 | 0 | `ok_with_gaps` | `ok` |
| P20 | 446 | 482 | 1,881 | 0 | 0 | 0 | yes | 0 | 2 | 1 | 0 | 0 | `ok_with_gaps` | `ok` |
| P21 | 419 | 416 | 1,633 | 0 | 0 | 0 | yes | 1 | 0 | 1 | 0 | 0 | `ok_with_gaps` | `ok` |
| P22 | 460 | 471 | 1,824 | 0 | 0 | 0 | yes | 1 | 0 | 3 | 0 | 0 | `ok_with_gaps` | `ok` |
| P23 | 488 | 562 | 2,143 | 0 | 0 | 0 | yes | 2 | 16 | 1 | 13 | 0 | `ok_with_gaps` | `ok` |
| P24 | 536 | 587 | 2,272 | 0 | 0 | 0 | yes | 0 | 7 | 6 | 0 | 0 | `ok_with_gaps` | `ok` |
| P25 | 404 | 485 | 1,849 | 0 | 0 | 0 | yes | 1 | 3 | 2 | 0 | 0 | `ok_with_gaps` | `ok` |
| P26 | 491 | 524 | 1,965 | 0 | 0 | 0 | yes | 1 | 2 | 4 | 16 | 0 | `ok_with_gaps` | `ok` |
| P27 | 478 | 510 | 2,009 | 0 | 0 | 0 | yes | 1 | 4 | 5 | 0 | 0 | `ok_with_gaps` | `ok` |
| P28 | 438 | 497 | 1,900 | 0 | 0 | 0 | yes | 1 | 4 | 7 | 245 | 0 | `ok_with_gaps` | `unreliable` |
| P29 | 409 | 474 | 1,834 | 0 | 0 | 0 | yes | 2 | 5 | 6 | 0 | 0 | `ok_with_gaps` | `ok` |
| P30 | 387 | 474 | 1,861 | 0 | 0 | 0 | yes | 1 | 4 | 5 | 243 | 0 | `ok_with_gaps` | `unreliable` |
| P31 | 482 | 537 | 2,085 | 0 | 0 | 0 | yes | 2 | 3 | 2 | 0 | 0 | `ok_with_gaps` | `ok` |
| P32 | 492 | 552 | 2,127 | 0 | 0 | 0 | yes | 2 | 11 | 20 | 0 | 0 | `ok_with_gaps` | `ok` |
| P33 | 545 | 588 | 2,221 | 0 | 0 | 0 | yes | 1 | 9 | 3 | 0 | 0 | `ok_with_gaps` | `ok` |
| P34 | 465 | 529 | 1,994 | 0 | 0 | 0 | yes | 1 | 9 | 7 | 0 | 0 | `ok_with_gaps` | `ok` |
| P35 | 475 | 504 | 1,996 | 0 | 0 | 0 | yes | 2 | 5 | 4 | 0 | 0 | `ok_with_gaps` | `ok` |
| P36 | 536 | 552 | 2,098 | 0 | 0 | 0 | yes | 1 | 4 | 7 | 0 | 0 | `ok_with_gaps` | `ok` |
| P37 | 598 | 593 | 2,233 | 0 | 0 | 0 | yes | 1 | 3 | 2 | 0 | 0 | `ok_with_gaps` | `ok` |

Typing faults, source gaps and lineup breaks are the counts the gate uses. P03 is the game whose every row is credited to one team: its on-floor labels map to neither side, so its 4,040 label faults are counted apart.

</details>

<details><summary><b>Every break kind with its class (42)</b></summary>

| Break kind (the counter the fold writes, with its context) | Class | Cause | Breaks | Games | How classed, instances | Proposal | What was seen |
|---|---|---|---|---|---|---|---|
| IV onFloor at an instant start differs from the substitution-row lineup | source_gap | `lineup_mismatch` | 49 | 4 | measured, 49 | - | Four games, 1 to 21 instants each, every game in one stretch: a substitution row is missing or late, the on-floor list differs by one or two players, and a later substitution row heals it. |
| IV onFloor at an instant start differs from the substitution-row lineup \| lineup seeded from a first row without five and five | spec_fault | `lineup_seed` | 420 | 2 | measured, 420 | HP-6 | Two games: the first row lists 9 players, the harness takes the starting five from that one row, and every later instant differs by the one missing player (209 and 211 instants). |
| IV lineup not 5 players after a substitution group | source_gap | `lineup_mismatch` | 5 | 2 | measured, 17 | - | Counted per game: the same games and stretches as the on-floor difference; an in-row or an out-row of a group is missing. |
| IV lineup not 5 players after a substitution group \| lineup seeded from a first row without five and five | spec_fault | `lineup_seed` | 127 | 5 | measured, 115 | HP-6 | The two games with a 9-player first row (36 and 32 groups) and the game whose on-floor labels map to no side (47). |
| LIN-01 on-floor label that maps to neither side (player left out) | label_fault | `unknown_floor_label` | 4,040 | 1 | measured, 4,040 | HP-1 | One game: every on-floor entry carries a label that no row of the pull carries. The same game has one side on every row. |
| IV single free throw before the bonus with no shot (technical not typed?) \| pull without free-throw numbers | spec_fault | `free_throw_text` | 74 | 9 | read, 14 | HP-5 | Nine pulls word a free throw without "k of n". The harness then sees every trip as one shot. 14 of 14 read are two-shot trips. With HP-5 tried on the input rows 74 fall to 2. |
| IV single free throw before the bonus with no shot (technical not typed?) | spec_fault | `free_throw_trip` | 5 | 5 | read, 5 | SP-5 | Four and-ones whose made basket is 2 to 4 s before the foul (the harness looks 1 s back); one technical foul with one shot. |
| TRN-03 T22 during live play (dead ball missing from PBP) | source_gap | `missing_dead_ball` | 53 | 29 | read, 10 | - | Substitution rows after a steal, a turnover, a rebound or a made basket, with no row for the whistle that allowed them (10 of 10). |
| TRN-03 T22 during live play (dead ball missing from PBP) \| timeout row of the same instant listed after the substitutions | spec_fault | `row_order` | 10 | 8 | read, 2 | SP-7 | The timeout that stopped play is listed after the substitutions made during it; ORD-03 keeps that order. With SP-7 tried on the input rows 10 fall to 0. |
| TRN-03 T12 from S2 \| foul and free throws on two clock readings | spec_fault | `free_throw_trip` | 28 | 14 | read, 9 | SP-5 | The free throws carry a clock 1 to 3 s after their foul, or the second one 1 to 2 s after the first. The harness pairs a foul with free throws of the same instant only, types the foul as a throw-in and meets the free throws in S2. With SP-5 tried on the input rows 28 fall to 0. |
| TRN-03 T12 from S6 \| foul and free throws on two clock readings | spec_fault | `free_throw_trip` | 2 | 2 | measured, 0 | SP-5 | As the row above; 1 falls to 0 with SP-5 tried. |
| TRN-03 T12 from S2 | spec_fault | `free_throw_trip` | 22 | 8 | read, 7 | SP-5 | A second free throw after substitutions or more than 3 s after the first (3), a foul 6 s before its free throws (1), two trips in one instant (1), technical-foul trips (2). All are trips the instant rule does not pair. |
| TRN-03 T12 from S4 | spec_fault | `free_throw_trip` | 1 | 1 | measured, 0 | SP-5 | One instance in a pull without free-throw numbers; it falls to 0 with HP-5 and SP-5 tried. |
| TRN-03 T12 from S3 | spec_fault | `free_throw_trip` | 1 | 1 | family, 0 | SP-5 | One instance, only in the game that fails step 2 of the gate; classed with the other free throws met outside S8. |
| POS-02 two possessions in a row for one side inside a period \| at a free-throw trip | spec_fault | `free_throw_possession` | 48 | 19 | read, 9 | SP-6 | The second possession is opened by the last made free throw: an and-one whose basket sits on an earlier clock (3), free throws by the side that did not hold the ball, for which no possession is opened (3), technical-foul trips after which the ball goes back (2), one missing change of control. With SP-5 tried 32 fall to 18; SP-6 cannot be tried on the input rows. |
| POS-02 two possessions in a row for one side inside a period \| in the opening possession of a period | spec_fault | `opening_possession` | 10 | 10 | read, 9 | SP-4 | Second half: the first on-ball row belongs to the side the inferred arrow did not give the ball to (9 of 9). |
| POS-02 two possessions in a row for one side inside a period | source_gap | `missing_change_of_control` | 49 | 12 | read, 8 | - | The echo, one grain up, of an event by the side without the ball: no row for the change after made free throws (3), two turnover rows around a technical foul (2), a review that changed the ball (1), two rows of one second in the wrong order (2). |
| POS-01 points scored while no possession is open \| in the opening possession of a period | spec_fault | `opening_possession` | 3 | 2 | read, 3 | SP-4 | Both extra-period games: the pull has no jump-ball row for the extra period, so no possession is open when the first points fall (3 of 3). |
| IV shot by the team without the ball | source_gap | `missing_change_of_control` | 106 | 20 | read, 15 | - | Mixed: the same side shoots again after its made last free throw with no row for the change (6, one of them a technical-foul trip, which is SP-6), a rebound or steal row is missing (5), two rebound rows for one miss (1), a review outcome (1), row order inside one second (2). |
| IV shot by the team without the ball \| in the opening possession of a period | spec_fault | `opening_possession` | 13 | 11 | read, 5 | SP-4 | First shot of the second half by the side the arrow did not name (4); first shot of an extra period with no possession open (1). |
| IV offensive rebound by the team without the ball | source_gap | `missing_change_of_control` | 23 | 12 | read, 8 | - | Follows an earlier missing change of control (3), a missing shot row (1), two rebound rows for one miss (2), a rebound row listed after the made tip (1), a foul and a steal of one second in the wrong order (1). |
| IV offensive rebound by the team without the ball \| at a free-throw trip | spec_fault | `free_throw_trip` | 13 | 11 | read, 6 | SP-5 | Rebound of a missed free throw in a trip the harness did not pair or could not number (6 of 6). With the proposals tried 11 fall to 5. |
| IV offensive rebound by the team without the ball \| in the opening possession of a period | spec_fault | `opening_possession` | 2 | 2 | read, 1 | SP-4 | Second half, before the first change of control. |
| IV defensive rebound by the team with the ball | source_gap | `missing_change_of_control` | 25 | 8 | read, 7 | - | Follows an earlier missing change of control (4), a loose-ball foul listed before the rebound (1), two defensive rebound rows (1), a block with no row for the recovery (1). |
| IV defensive rebound by the team with the ball \| at a free-throw trip | spec_fault | `free_throw_trip` | 24 | 17 | read, 7 | SP-5 | Rebound of a missed free throw after an and-one basket on an earlier clock, or in a trip without numbers (7 of 7). With the proposals tried 23 fall to 3. |
| IV defensive rebound by the team with the ball \| in the opening possession of a period | spec_fault | `opening_possession` | 5 | 5 | read, 5 | SP-4 | First miss of the second half by the side the arrow did not name (5 of 5). |
| IV turnover by the team without the ball | source_gap | `missing_change_of_control` | 10 | 4 | read, 3 | - | Two turnover rows, one per side, at a technical foul (2); a turnover and a foul of one side in one second (1). |
| IV turnover by the team without the ball \| in the opening possession of a period | spec_fault | `opening_possession` | 3 | 3 | read, 3 | SP-4 | First row of the second half is a turnover by the side the arrow did not name (3 of 3). |
| TRN-03 T06 from S2 | source_gap | `missing_foul_or_shot` | 6 | 6 | read, 5 | - | An offensive rebound with no shot row before it (2), two rebound rows for one miss (2), a rebound row listed after the made tip (1). |
| TRN-03 T06 from S2 \| at a free-throw trip | spec_fault | `free_throw_trip` | 8 | 7 | read, 4 | SP-5 | Rebound of a missed last free throw on the next clock reading, in a trip the harness ended early (4 of 4). With the proposals tried 8 fall to 4. |
| TRN-03 T08 from S2 | source_gap | `missing_foul_or_shot` | 5 | 4 | read, 4 | - | A defensive rebound with no shot row before it (2), a loose-ball foul listed before the rebound (1), a timeout listed between the miss and the rebound (1). |
| TRN-03 T08 from S2 \| at a free-throw trip | spec_fault | `free_throw_trip` | 13 | 8 | read, 6 | SP-5 | As T06 from S2 at a free-throw trip (6 of 6). With the proposals tried 13 fall to 3. |
| TRN-03 T08 from S8 \| at a free-throw trip | spec_fault | `free_throw_trip` | 1 | 1 | measured, 0 | HP-5 | One instance in a pull without free-throw numbers; it falls to 0 with HP-5 tried. |
| TRN-03 T08 from S3 | source_gap | `duplicate_rebound` | 4 | 3 | read, 3 | - | Two rebound rows for one miss, one per side or two for one side (3 of 3). |
| TRN-03 T08 from S4 | source_gap | `duplicate_rebound` | 4 | 3 | read, 3 | - | As T08 from S3 (3 of 3). |
| TRN-03 T06 from S3 | source_gap | `duplicate_rebound` | 3 | 3 | read, 2 | - | A defensive and an offensive rebound row for one miss (2 of 2). |
| TRN-03 T06 from S4 | source_gap | `duplicate_rebound` | 2 | 2 | read, 2 | - | Two offensive rebound rows for one miss (2 of 2). |
| IV timeouts left below 0 | source_gap | `timeout_count` | 2 | 1 | read, 2 | - | One extra-period game: two team timeouts in the last 21 s of the second half beyond the budget the harness holds. Not settled whether a row is credited to the wrong side or the budget rule is short (OQ-DP-TN-6). |
| TRN-03 timeout during a try or loose ball | source_gap | `row_order` | 1 | 1 | read, 1 | - | A team timeout listed between a missed shot and its rebound row. |
| TRN-03 T16 from S5 | source_gap | `row_order` | 1 | 1 | read, 1 | - | The same instance as the row above, counted a second time by the harness (HP-8). |
| TRN-03 T04 from S1 \| in the opening possession of a period | spec_fault | `opening_possession` | 1 | 1 | read, 1 | SP-4 | First shot of an extra period that has no jump-ball row. |
| TRN-03 T22 from S1 \| in the opening possession of a period | spec_fault | `opening_possession` | 2 | 2 | read, 2 | SP-4 | Substitution rows at the first clock of an extra period, typed after the inferred tip (2 of 2). |

</details>

### 4.7 Acceptance

| Acceptance row | Metric | Scope | Threshold | Status | Measured, or why not | Results | On fail |
|---|---|---|---|---|---|---|---|
| ACC-DP-TN-1 | flagged columns without a disposition and tokens introduced by the pack | schema/tables, schema/platform_changes.yaml (ALG-TN-1) | 0 and 0 | met |  | `tests/platform/test_platform_spec.py` | spec defect - add the disposition or rename the new column |
| ACC-DP-TN-2 | untyped transitions, segment breaks, view cells that differ, rows of a side-credited play type without a side | every held game, pbp_only | 0, 0, 0 and 0 in total | met | 0 untyped, 0 outside the listed dimensions, 0 segment breaks, 0 of 601,863 view cells differ, 0 of 17,251 rows of a side-credited play type without a side (37 games, 19,226 transitions, 74,137 segments) | `results/platform_test/team_neutral.json#totals.machine_gate` | state-machine fault - proposal to schema/platform_changes.yaml, game not ok |
| ACC-DP-TN-3 | games with the same transitions and segments on a second run, and with team names and team ids replaced by codes | every held game | all games, both | met | 37 of 37 on a second run; 37 of 37 with every team label and team id replaced | `results/platform_test/team_neutral.json#totals.repeatable` | a hidden dependence on order or on a name - spec fault |
| ACC-DP-TN-4 | final score equal to the game record; points of all possessions equal to the final score; largest possession difference per period group | every held game that passes step 2 of the gate | equal in every game, both; difference &lt;= gate_possession_diff_max | **failed** | final score equal in 36 of 36 games (37 of 37 over all games); points of all possessions equal to the final score in 36 of 36; possession difference over 1 in 12 of 36 games (largest 3)<br>The two score parts hold. The possession part does not: in 12 of 36 games one side has 2 or 3 possessions more than the other in a half. The fold gives one side two possessions in a row 53 times in 4,928 (POS-02): 42 times through typing faults of ours at free-throw trips and at the start of a period (SP-4, SP-5, SP-6), 11 times through a change of control the pull has no row for. Each of the 12 games carries one more counted break; none is blocked. Expected to hold after SP-4 to SP-6; to be shown by a new run. | `results/platform_test/team_neutral.json#totals.game_facts` | pbp_status = broken_score, or one more counted break for the game |
| ACC-DP-TN-5 | cells that differ between fold(mirror(x)) and mirror(fold(x)); players given a side by default | every held game that passes the game gate | 0 and 0 | met | 0 cells differ in 36 of 36 gate-passing games (37 of 37 over all games); 0 players placed by default. The replaced name rule: 8 cells differ in P03 and 4,040 entries are placed by default | `results/platform_test/team_neutral.json#mirror` | a side asymmetry - spec fault with a proposal |
| ACC-DP-TN-6 | cells that differ between the focus views of one team on a game and on its mirror (side_focus and site_focus must come out exchanged); cells that differ between the view of team A and the view of team B with focus and other swapped | both teams of every held game (74 focus views) | 0 and 0 | met | 0 of 263,072 cells differ over 74 views; 0 cells differ between the two teams of a game after the swap; 0 of 17,500 rows break the sum rule; 37 of 37 calls without a focus team refused | `results/platform_test/team_neutral.json#focus_views` | view defect |
| ACC-DP-TN-7 | games with a gate status; status of the one-sided game; made-up games that must fail the gate | every held game; six made-up failing games | every game has pbp_status and lineup_status; P03 = broken_attribution; every made-up failing game gets its status | met | 37 of 37 games have both statuses: 36 ok_with_gaps and 1 broken_attribution (P03); lineup_status 34 ok and 3 unreliable (P03, P28, P30). Met on caps fitted to the same games: the caps on counted breaks (50), lineup breaks (60) and the clock gap (120 s) were set after seeing these 37 games, the largest held values are 31, 24 and 43 s, so no held two-sided game can fail a cap, and P03 is stopped earlier by its side share (0.00 against 0.25). The answer to OQ-DP-TN-4 (count our typing faults like gaps) is applied before Aldemir has given it. What does reject: six made-up games in tests/platform/test_team_neutral.py (a period removed, the middle of a half removed, the end removed, baskets moved to the other side, a record that is not final, no record), each with its status. No held game is broken_coverage or broken_score, and the credit check differs only on P03 (58 points on the wrong side). | `results/platform_test/team_neutral.json#gate` | gate defect |
| ACC-DP-TN-8 | break kinds without a class; spec_fault kinds without a proposal | every break of every held game | 0 and 0 | met | 0 of 42 kinds without a class; 0 of 24 spec_fault kinds without a proposal (5,224 breaks: 836 spec_fault, 348 source_gap, 4,040 label_fault in one game) | `results/platform_test/team_neutral.json#breaks` | read the kind (ALG-TN-6) or write the proposal |
| ACC-DP-TN-9 | the machine gate and the game gate on a game the focus programme does not play | at least 10 D-I games of other teams | as ACC-DP-TN-2 and ACC-DP-TN-7 | not yet testable | We hold no game between two other teams and this baseline makes no network call (OQ-DP-TN-1). Name-blindness and the mirror test are the evidence until then. Two couplings to the focus programme are stated, not hidden. One is data: one team id is in all 37 held games, and the two games-list files hold that team's schedule only. One was code and is removed in 0.1.1: the loader found a game record only in a file whose name carries the programme (\*\_games_msu\*), so the first game of two other teams would have stopped item 1 and, through it, items 2 to 4. The loader now reads any games file and finds the record by game id; a game without a record gets pbp_status missing_record. Tested with the record file renamed (tests/platform/test_team_neutral.py). | - | spec fault |
| ACC-DP-TN-10 | site values of the team rows | every held game | neutral on both rows of every neutral-site game; one home and one away row elsewhere | met | 16 neutral rows in 8 games; 29 home and 29 away rows in the other 29; the rule holds in 37 of 37 | `results/platform_test/team_neutral.json#neutral_site` | view defect |

### 4.8 The prototype

- **Tool:** `tools/specgen/platform/fold_all.py`. **Results:** `results/platform_test/team_neutral.json`. Status: run.
- **Run again:** `python tools/specgen/platform/fold_all.py --check` runs the prototype on the private data and compares with the results file (times left out).
- **Private outputs:** state_transitions, state_segments and game_gate_results per game in the layout of cross_item.layout: 111 partitions, 93,400 rows, 2.6 MB, under the private scratch of label ev-team_neutral; one run record per run.

What the prototype proved:

- The pbp_only fold ran on all 37 held games: 0 untyped transitions, 0 segment breaks, 0 of 601,863 view cells different. It reads one game row and one pull and nothing else: the same rows and ids on a second run and with every team label and team id replaced (37 of 37).
- The stored state has no preferred side: fold(mirror(x)) = mirror(fold(x)) on 37 of 37 games, ids included, 0 cells different, break counters equal. The name rule of the harness fails it in one game (8 cells) and places 4,040 on-floor entries by default; the label map places none by default.
- 74 focus views (both teams of every game): 0 of 263,072 cells differ between a game and its mirror; the view of one team is the view of the other with focus and other swapped; a call without a focus team is refused; a team that does not play gets no rows.
- The game gate gives every game a status: 36 ok_with_gaps and 1 broken_attribution (P03: one side on every row, final score right, machine gate clean, so R-MD-35 as written passes it). No game is ok: every game holds 1 to 31 counted breaks.
- All 5,224 breaks have a class. 42 kinds: 24 are faults of our typing (836 breaks, 547 of them from one cause, a 9-player first row), 17 are source gaps (348), 1 is a label fault (4,040, one game). Without lineup breaks the 36 two-sided games hold 396 breaks: 252 ours, 144 the source's.
- Three typing proposals were tried on the input rows (SP-5, HP-5, SP-7): breaks without lineup fall from 396 to 216, with the machine gate and the final score intact in 36 of 36 games.
- Found on the way: the second-half opening possession taken from the arrow is contradicted by the first rows in 15 of 36 games; both extra-period games score before any possession is open; 9 pulls word free throws without a number; one side gets two possessions in a row 53 times in 4,928 possessions, which the harness count could not see; the game record of 2 games was a schedule pull (0-0) until the latest pull was read.
- Review loop 1 (2 Dec): the gate also checks coverage and credit. On the held games the largest stretch of game clock without a row is 43 s (cap 120 s), no period is without rows, the points sit on rows of the side that scored them in 36 of 37 games (P03 is off by 58 a side), and 0 of 17,251 rows of a side-credited play type are without a side. A game no games file names gets the status missing_record instead of stopping the run.
- Not proved on held games: that the coverage, score and credit steps reject. No held game fails them; six made-up games in the tests do, each with its status. The three caps were set after seeing the 37 games.
- Not proved: the literal test of R-MD-35 on a game the focus programme does not play (ACC-DP-TN-9; no such game is held).

### 4.9 Proposals this item wrote against other files

| Proposal | Against | Change | Why, or the fault | Evidence | What the integration did with it |
|---|---|---|---|---|---|
| SP-4 | config/state_machine.yaml (T01, pbp_mapping) | Open the first possession of every period after the first for the side of its first on-ball row (shot, turnover, the side fouled); set the arrow from it and mark both inferred. Type substitutions listed at the first clock of a period before the period starts. | The opening possession of the second half is taken from an arrow the play-by-play cannot follow (a held ball has no row), and an extra period without a jump-ball row opens no possession at all. | results/platform_test/team_neutral.json#proposals.SP-4 | in_change_set: state_machine_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| SP-5 | config/state_machine.yaml (pbp_mapping.shooting_fouls), tools/state/k09_fold.py (functions \_foul, \_free_throw, reorder) | Pair by sequence: the free throws that follow a foul with no on-ball row between belong to it, whatever the clock; an and-one keeps the possession of the basket open. The clock of the foul is the clock of the trip. | A foul is paired with free throws of the same clock second only. The pull puts 1 to 3 s between a foul and its free throws, between two free throws of one trip, and between an and-one basket and its foul. | results/platform_test/team_neutral.json#proposals.SP-5 | in_change_set: state_machine_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| SP-6 | config/state_machine.yaml (T10, T12) | A trip is a possession of the shooting side when that side did not hold the ball. After a technical-foul trip the ball goes back to the side entitled at the interruption. | A trip by the side that did not hold the ball opens no possession for the shooters, and the last made free throw of a technical-foul trip gives the ball to the other side. | not measurable on the input rows; 18 POS-02 breaks at a free-throw trip remain after SP-5 | in_change_set: state_machine_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| SP-7 | config/state_machine.yaml (pbp_mapping.ordering_fixes, ORD-03) | A timeout row sorts before the substitution rows of its instant. | Inside one instant a timeout row listed after the substitutions made during it stays after them. | results/platform_test/team_neutral.json#proposals.SP-7 | in_change_set: state_machine_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| SP-8 | config/state_machine.yaml (integrity) | Add POS-01 (every point lies in a possession) and POS-02 (inside a period possessions alternate), counted from the state, not from the changes. | No integrity rule looks at possessions. Points scored with no possession open and two possessions in a row for one side pass unseen. | results/platform_test/team_neutral.json#breaks.kinds | in_change_set: state_machine_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| HP-5 | tools/state/k09_fold.py (function ft_k_of_n and its callers) | When no free-throw row of a pull carries a number: number the free throws of one side in one trip by the score after the row, a made one before a missed one at the same score. | The number of a free throw is read from the words "k of n". Nine held pulls use a wording without them. | results/platform_test/team_neutral.json#proposals.HP-5 | in_change_set: harness_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| HP-6 | tools/state/k09_fold.py (function Typer.run), config/state_machine.yaml (pbp_mapping.lineups) | Seed from the first instant whose on-floor list has five and five. When the on-floor list has five and five and differs from the substitution-row lineup for lineup_resync_instants instants in a row, take the on-floor list and count one re-sync. | The starting lineups are the on-floor list of the first row. Two held games list 9 players there and are wrong by one player for the whole game. | results/platform_test/team_neutral.json#breaks.kinds | in_change_set: harness_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |
| HP-7 | tools/state/k09_fold.py (function possession_balance) | Count every rise of possession_seq by the side in possession after it, per period. | Counts a possession only when possession_team changes, so a second possession for the same side is not counted and the two sides always look balanced; extra periods are not counted. | results/platform_test/team_neutral.json#totals.game_facts | in_change_set: harness_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5). Until then every count of possessions in this pack is taken from the state (rule X-17). |
| HP-8 | tools/state/k09_fold.py (function \_timeout) | Raise one. | A timeout during a try raises two counters for one event. | results/platform_test/team_neutral.json#breaks.kinds | in_change_set: harness_proposals of schema/platform_changes.yaml (not applied; OQ-DP-TN-5) |

## 5. Item 2. One SQL query layer by metric id

**The ask.** One SQL query layer that serves every stat by its metric-registry id (Aldemir, 19 Oct).

- **Now exact.** The lake layout. Eleven grain views. A binding per metric, compiled to SQL and tied to the registry's formula text by a hash. One entry point: metric(id, grain, keys, filters, parameters, as_of_event, variant). A status on every answer. A session bound to one snapshot.
- **Proved.** 54,830 of 54,830 served rows equal a second computation; the 46 required ids (70 bound) answer by id through the one entry point.
- **Open.** DuckDB itself has not run the SQL; SQLite ran the same text through a shim (ACC-DP-QL-11). 69 of the registry's 402 computable-now entries are served; 182 need a table the lake does not have yet. stat_corrections does not yet hold what this layer serves (ACC-DP-PV-9, failed).
- **Live rows sharpened or split:** R-EN-18, R-EN-07, R-EN-23.

### 5.1 Requirement rows

In the format of the live requirements, ready to paste. The last column is the inbox reference.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
|---|---|---|---|---|---|---|---|
| R-EN-18 | Shall | **Priority.** Every stat leaves the platform through one entry point, metric(metric_id, grain, keys, filters, parameters, as_of_event, variant), run in SQL (DuckDB dialect) over the Parquet lake. A view, a dashboard, a report or a model feature asks by id only and never holds a formula of its own. Where the registry holds several values under one id (wins, losses and share won; points scored and allowed; two forms of one rate), the caller names the one it wants as the variant; the first variant of the binding is the default. | the entry point and its answer rows (N-EN-30) | n/a | A metric without a binding answers status not_bound; a metric whose registry formula changed after it was bound answers stale_binding. Neither returns a value. A grain, filter, parameter, variant or cut the binding does not have is refused with an error, never guessed. The layer stays private (R-EN-23): its SQL text and bindings are public, its lake and every answer row are under the private root, and a results file holds aggregates only (rule X-10, resolution C17). | Every metric id of the named list first_bindings is answered through the entry point for every held game; coverage of the registry is counted by tier and by reason (ALG-QL-6); a second consumer that asks the same id gets the same binding_hash and the same value; a value a product showed equals the same query asked again; each of the ten common queries (schemas.common_queries) returns in under query_time_budget_s over two games on the laptop. The last clause is the Shall timing test of the live R-EN-18 (merged in from R-EN-13), kept as a Shall. | 013 (sharpens R-EN-18) |
| N-EN-27 | Shall | The lake is plain Parquet files in the layout of cross_item.layout: one partition per (table, stage, output key, game, pass), a manifest per partition and an append-only current pointer. The files are the stored truth; the SQL engine only reads them. No database file is a source of truth. | the lake folders, manifests and pointers | files; bytes | none | A manifest on 100 % of partitions; a pointer for every (table, game, pass); building the lake twice into two empty folders gives equal file hashes for every partition. | 013 (splits R-EN-18) |
| N-EN-28 | Shall | One view per grain of the fixed list (frame, second, event, possession, chance, lineup_stint, player_game, team_game, game, player_season, team_season). The view text is SQL in the repo, with a header that names its grain, key, filter columns, clock or tip column and gate column. Every binding reads exactly one grain view, so a row of the player view carries the totals of the player's team and of the other team that a player rate divides by. Season grains are aggregations of the game grains. A grain view keeps every stored row; the numbers the fold counted for a game that failed the game gate are not served (DD-QL-8), by the entry point or by a focus table macro. | views v_event, v_possession, v_chance, v_lineup_stint, v_player_game, v_team_game, v_game, v_player_season, v_team_season; v_second and v_frame defined, not served; table macros focus_game and focus_possession | n/a | v_second and v_frame are defined (columns in schema/platform_changes.yaml) and answer no_data until state_second and state_frame exist. Four columns of v_event, two of v_possession, two of v_chance and five of v_lineup_stint that the change set lists are not served yet (schemas.not_served_yet). | Each served view returns one row per key of its grain (0 duplicate keys, 0 null keys) on every held game; row counts equal the stored tables; the focus table macros equal the focus views of item 1 cell for cell and give 0 rows of a game that failed the gate. | 013 (splits R-EN-18) |
| N-EN-29 | Shall | A metric is served only through a binding: its id, the grain view (or the two views, team row and player row, when the same text holds on both) it reads, named component aggregations (sum, max, min, count or row count over one SQL expression each; a condition is written as CASE inside the expression), a value expression over components, parameters and other metric ids, the component that is n, unit, parameters with the registry defaults, the minimum n and the interval method. A binding may hold named variants: value expressions under one id. The binding stores the sha256 of the registry's formula text it was written against. A rate is numerator over denominator of summed components, so it re-aggregates from game to season without a second formula. A row enters a value only when every component the value or n names is there on it: a row that lacks one enters no component, and the answer counts it (n_rows_left_out). So a season rate reads its numerator and its denominator from the same games, and equals the ratio of the summed components of its own game answers. The compiled SQL text depends on the metric, the grain and the variant only: every key, filter and cut is in the text as an optional predicate, so two calls with different filters run the same text. | the binding file and the compiled SQL text with its binding_hash | n/a | A metric that is not a sum-then-divide (a median, a rank, a rating fitted over a season) is bound with kind: custom and a full SQL text; it must say regrain: none. No custom binding is written yet. A largest or smallest value re-aggregates as the largest of the largest (regrain: extreme). | Every binding compiles; its formula hash equals the registry's; for every ratio binding the components of a season row equal the summed components of its game rows; no game answer holds some of its components and not others; the count of season rows that leave a game row out, and of season rows where the mean of the game values would give another number, is reported. | 013 (new) |
| N-EN-30 | Shall | Every answer row carries metric_id, variant, grain, the grain keys, value, n, the unit of n, the interval (lo, hi, method, level), the minimum n and min_n_met, status, unit, the component values, the rows read and the rows left out because a component was missing on them (n_rows, n_rows_left_out), the box the rows were read from (official, pbp_fold or mixed), binding_hash, registry_version, snapshot_id and lineage_handle. A value that cannot be computed is null with status undefined (zero denominator), no_data (no input row, or no row on which every component is there) or not_bound; it is never 0. A value below its minimum n is returned with status below_min_n, for description only. | answer rows | per metric | Counting stats have no interval (method none). A single game has no interval for a per-possession rate (the registry calls it descriptive). | On the held games: 0 answers with a null field among metric_id, grain, status, binding_hash, snapshot_id, lineage_handle; every zero-denominator case answers undefined; a player without a row answers no_data. | 013 (new) |
| N-EN-31 | Shall | A session is opened with as_of_known (a UTC time, or latest), optional pins (a state_version per game) and the box mode (official_then_fold, or fold_only for any game from play-by-play alone). Opening binds one output per (table, game, pass) and gives the snapshot_id (ALG-QL-1). as_of_event is an argument of the metric call: a cut inside a game (period, seconds remaining) on a binding whose view has a clock, or a cut over games (tip time before a cut-off) on a binding whose view has a tip time. A needed output that is not built is an error, never a silent fall back to another version. A bound file that does not hash to what its manifest says is an error too (E-MANIFEST): a snapshot id names content, so one id never stands for two values. | the session binding; snapshot_id | UTC time; (period, s) | A cut inside a game on a binding that reads whole-game box rows is refused (E-AS-OF): the official box has no clock. | A session opened as of a time before a correction returns the values served before it; opened as latest, the values of a clean lake built from the corrected file alone; the two carry different snapshot ids. A pin to the old state version binds the outputs of the as-of session and carries its snapshot id (the id names content, not the way it was asked). A pin to a version that is not built raises the error. A partition file changed by hand with its row count kept raises E-MANIFEST. A halftime cut equals the first-half points of the score track. | 013 (new) |
| N-DQ-20 | Shall | A served value equals its reference. For every bound metric: a second computation that shares no code with the binding, the compiler or the views. For a metric the publisher shows: the published value within half a unit of its last digit. For a metric the L4 reproduction checked: the stored reproduction values. A value served from the fold alone is compared with the official box where both exist. | the comparison tables of the prototype | per metric | A mismatch with a known cause (the source defines the stat differently; the box and the play-by-play disagree) is listed with the cause and the count; it is not hidden and not counted as a match. Where the cause is a definition, the call that reproduces the publisher's number (a parameter or a variant) is named and must match. | For every binding, grain and variant: matches, mismatches and causes. Counting stats from the official box: 100 % equal. Ratios: within value_abs_tolerance of the second computation. | 013 (splits R-EN-18) |
| N-EN-32 | Should | Beyond the Shall timing test of R-EN-18 (ten common queries over two games): a metric call over one season of one team returns within query_time_budget_s on the laptop, and opening a session over all held games within the same budget. | timings in the prototype result | s | Frame and second grains are out of scope until they are served. | Median and largest time of the calls of first_bindings over the held games. | 013 (splits R-EN-18) |

| Row | Test data | Acceptance rows |
|---|---|---|
| R-EN-18 | 37 held games; config/metrics.yaml 0.7.0 (1,591 metrics, 402 with computable_now = yes) | ACC-DP-QL-1 (met), ACC-DP-QL-2 (met), ACC-DP-QL-8 (met), ACC-DP-QL-11 (not yet testable), ACC-DP-QL-12 (met), ACC-DP-QL-15 (met) |
| N-EN-27 | 37 held games, the tables of the stage graph | ACC-DP-QL-3 (met) |
| N-EN-28 | 37 held games | ACC-DP-QL-4 (met), ACC-DP-QL-9 (met) |
| N-EN-29 | the 70 bindings of the prototype (239 texts) | ACC-DP-QL-5 (met) |
| N-EN-30 | 37 held games (54,830 answers); three made-up empty and zero cases in the synthetic tests | ACC-DP-QL-6 (met) |
| N-EN-31 | one synthetic correction (ALG-PV-6) on each of the 37 held games, the eight kinds in turn | ACC-DP-QL-7 (met), ACC-DP-QL-13 (met), ACC-DP-PV-6 (met) |
| N-DQ-20 | 37 held games; 70 official team-box rows (both teams of 35 games); 396 official player rows of one programme; the private L4 reference values | ACC-DP-QL-2 (met), ACC-DP-QL-14 (met) |
| N-EN-32 | 37 held games | ACC-DP-QL-10 (met) |

### 5.2 Design decisions

| Decision | Question | Choice | Why |
|---|---|---|---|
| DD-QL-1 | What is the stored truth and what runs the SQL? | Parquet files are the truth; DuckDB is an in-process reader that keeps nothing. | No server, nothing to back up but files, and the views are reviewable text. |
| DD-QL-2 | Where does the SQL of a metric live, and how is it tied to the registry's formula text? | A binding per metric id (components and a value expression) in one YAML file, compiled to SQL by a small compiler; the binding stores the sha256 of the registry formula text. | A rate is declared once as numerator over denominator and is correct at every grain; a registry edit shows up as a stale binding, not as a silently different number. |
| DD-QL-3 | How do as_of_known and state_version enter a query? | When the session opens: one output per (table, game, pass) is resolved from the pointer log and the base views are created over exactly those files. | Rule X-7: the version is chosen once, by the platform, and named in every answer. |
| DD-QL-4 | Which box numbers does a team-game or player-game row show when both an official box and fold-derived counts exist? | The official box when it exists (box_source = official), else the fold-derived counts (box_source = pbp_fold); a session opened in box mode fold_only binds no official box, so the fold-derived numbers stay queryable for reconciliation. The answer row says which box its rows were read from. | The best number available, with its source on the row and on the answer. The box mode is a property of the session, like the version: it is in the snapshot id and never a filter a consumer could forget. |
| DD-QL-5 | What does a call return when the sample is small or empty? | The value (or null) with n, min_n_met and a status; the consumer must show the status. | conventions.none_value. |
| DD-QL-6 | Which grains are the fixed list? | The eight of R-EN-18 plus team_game, game and player_season. | Most box metrics live at team-game and game grain and every rating at a season grain. The one-by-one mapping of the registry's level text to the eleven is not done yet (OQ-DP-QL-2). |
| DD-QL-7 | The registry holds several values under one id (14 of the 70 ids bound here). How does a caller ask for one? | A binding holds named variants (a value expression each); the call names one; the first is the default; the variant is in the answer row and in the compiled text, so in binding_hash and lineage_handle. | Measured: wins, losses and share won; points scored and allowed; made and attempted free throws per field-goal try; counted possessions and the publisher's possessions are each one id in the registry. |
| DD-QL-8 | What is served of a game that failed the game gate of item 1? | The grain views keep every stored row and show the gate status; the team and player views take no fold-derived box row of a failed game; the compiler adds the gate predicate to every binding on a view that declares a gate column, and the focus table macros of the fold carry the same predicate. | ALG-TN-4: nothing of a failed game is used. A team of that game with an official box is still served from the box; without one it answers no_data. |
| DD-QL-9 | How does a pin to a state version find the outputs below the fold? | From the pointer logs: the fold output is the pinned one; every table below it takes the last output set while that fold output was current; the events take the output current when it was set. | Measured on a synthetic re-credited rebound: the old and the new state version share the possession partition; the pin by pointer log finds it for both. |
| DD-QL-10 | DuckDB is not installed. What runs the SQL of the prototype? | The same SQL text run by SQLite (Python standard library); Parquet read by pyarrow. The text is kept inside the part of the dialect both engines share, and a check rejects anything outside it. | Every SQL text of the repo is executed by a SQL engine today. What stays unproven is that DuckDB reads the same text (ACC-DP-QL-11): the script it would run is written out, never executed. |

<details><summary><b>Options not taken (21), each with the reason</b></summary>

| Decision | Option | Why not |
|---|---|---|
| DD-QL-1 | Load everything into one DuckDB database file. | One file that changes on every load cannot be content-addressed, versioned side by side or diffed; a crash can lose it. |
| DD-QL-1 | pandas functions per metric, no SQL. | R-EN-18 asks for SQL; Analyst Studio exports SQL (R-AS-06); a formula in Python is one more place a number is defined. |
| DD-QL-1 | A database server. | A research project on one machine; the largest play-by-play table of a season is about 75,000 rows. |
| DD-QL-2 | One hand-written SQL file per metric. | 1,591 files; the n, the interval, the null rule and the re-aggregation of a rate would be written again in each. |
| DD-QL-2 | A sql field in config/metrics.yaml. | The registry is the definition people read and it changes for reasons of meaning; every wording edit would be a code change and the file is already 109,000 lines. |
| DD-QL-2 | An outside semantic-layer tool. | Their contracts are what the binding copies; the tools add a service, and the one read in the research does not list DuckDB as a platform. |
| DD-QL-3 | Version columns in every table and a WHERE clause in every query. | One forgotten filter mixes two versions and doubles a count without an error. |
| DD-QL-3 | Each view joins all versions to the pointer table. | Correct, but every query opens the footers of every version, and an as-of time still needs a session value. |
| DD-QL-4 | Always the fold-derived counts. | R-DQ-15: counting stats equal the official box; play-by-play misses credits the box has (assists in 23 of 68 team rows). |
| DD-QL-4 | Only the official box. | We hold a player box for one programme only and no box at all for a game we never pulled one for; "any D-I game from play-by-play alone" would serve nothing. |
| DD-QL-5 | No row below the minimum n. | A missing row cannot be told from a bug; a single game is always below most minimums and is still wanted, as description. |
| DD-QL-5 | 0 when there is no data. | A 0 that means "unknown" is the commonest wrong number in sports tables. |
| DD-QL-6 | The eight of R-EN-18 as written. | Most box metrics live at team-game and game grain; without them the commonest calls have no view. |
| DD-QL-6 | Keep the registry's free-text level. | The field has 60 different leading tokens; nothing can be routed by it. |
| DD-QL-7 | Split every such registry entry into one id per value. | Right in the end, but it is a registry change of unknown size (the registry owner decides, OQ-DP-QL-4); the query layer must serve the registry as it is. |
| DD-QL-7 | An enum parameter that switches the formula. | A parameter is a number of one formula; a switch between formulas hidden in a parameter would give two texts one binding_hash. |
| DD-QL-8 | Serve the numbers with a flag. | The held failed game credits every row to one side: counted from its play-by-play, one team's field-goal attempts are off by 55 (L4 reproduction). A flag on a wrong number is still a wrong number in a season sum. |
| DD-QL-8 | Drop the rows of a failed game from the grain views. | A view that silently holds fewer rows than its table cannot be checked against it, and the rows are needed to see why the game failed. |
| DD-QL-9 | Walk the manifests: the output whose manifest names the pinned fold output as its input. | An output key is content. Two state versions that leave a slice unchanged share one partition below the fold, and its manifest names only the version that wrote it first; the pin to the other would find nothing. |
| DD-QL-10 | Re-implement each view and binding in pandas. | It would prove the numbers and nothing about the SQL: the text would never be run by anything. |
| DD-QL-10 | Install DuckDB in the test environment. | A new package needs the lead's or Aldemir's yes (OQ-DP-QL-1). It is the right end state. |

</details>

### 5.3 Schemas

| Table | Change | Grain and key | Columns (all of a new table; those this item names of an existing one) | Why, or note |
|---|---|---|---|---|
| `team_game_pbp` | new | one row per team and game, counted by the fold from play-by-play (not the official box)<br>key: `game_id`, `pass`, `team_id` | `row_id`, `game_id`, `pass`, `team_id`, `side`, `points`, `points_by_period`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `team_tov`, `pf`, `possessions`, `largest_lead`, `game_seconds` | Team box rows counted from the fold alone, so a game without an official box still serves the box-tier metrics, and so the fold can be compared with the official box cell by cell. |
| `player_game_pbp` | new | one row per player and game, counted by the fold from play-by-play (not the official box)<br>key: `game_id`, `pass`, `team_id`, `player_id` | `row_id`, `game_id`, `pass`, `team_id`, `player_id`, `side`, `seconds_played`, `points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `pf` | Player box rows counted from the fold alone, for the same two reasons as team_game_pbp. |
| `metric_value_log` | new | one row per metric value that left the query layer into a product (a published number)<br>key: `lineage_handle` | `lineage_handle`, `metric_id`, `registry_version`, `binding_hash`, `variant`, `grain`, `entity_keys`, `filters`, `parameters`, `as_of_known_utc`, `as_of_event`, `snapshot_id`, `value`, `n`, `status`, `consumer`, `served_utc` | One row per served value with its lineage handle, binding hash, variant and snapshot. It is how a view shows where a number came from and how a stat correction finds the values a product showed. |
| `team_box` | kept | as `schema/tables` | `game_id`, `team_id`, `points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `team_tov`, `pf`, `largest_lead`, `game_minutes`, `possessions_source` |  |
| `player_box` | kept | as `schema/tables` | `game_id`, `player_id`, `team_id`, `minutes`, `points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `pf` |  |

| View | Layer | Grain | Reads | Columns this item names | Why |
|---|---|---|---|---|---|
| `v_event` | grain | event | `events`, `possessions`, `chances`, `state_transitions`, `v_game` | `game_id`, `event_id`, `period`, `game_clock_s`, `order_index`, `side`, `team_id`, `event_type_code`, `score_value`, `scoring_play`, `home_score_after`, `away_score_after`, `pass`, `state_version`, `known_at_utc`, `pbp_status` | The event grain: one row per play-by-play event with its side, team, state version and game-gate status. possession_key and chance_key are served from possessions, chances and the transition the event triggered (column_redefinitions events.possession_id), so the view declares those three tables as reads (rule X-14). |
| `v_possession` | grain | possession | `possessions`, `v_game` | `game_id`, `possession_key`, `possession_id`, `team_id`, `defense_team_id`, `side`, `start_period`, `start_game_clock_s`, `end_period`, `end_game_clock_s`, `duration_s`, `points`, `n_chances`, `pass`, `state_version`, `known_at_utc`, `pbp_status` | The possession grain, keyed by possession_key, with the team on offence and on defence by team_id. |
| `v_chance` | grain | chance | `chances`, `v_game` | `game_id`, `chance_key`, `possession_key`, `chance_id`, `team_id`, `side`, `start_period`, `start_game_clock_s`, `end_period`, `end_game_clock_s`, `time_used_s`, `points`, `pass`, `state_version`, `known_at_utc`, `pbp_status` | The chance grain, keyed by chance_key, with its possession. |
| `v_lineup_stint` | grain | lineup_stint | `lineup_stints`, `v_game` | `game_id`, `stint_key`, `stint_num`, `team_id`, `side`, `lineup_key`, `start_period`, `start_game_clock_s`, `end_period`, `end_game_clock_s`, `duration_s`, `lineup_status`, `pass`, `state_version`, `known_at_utc`, `pbp_status` | The lineup-stint grain, keyed by stint_key, one row per side and stint. |
| `v_player_game` | team_keyed | player_game | `player_box`, `player_game_pbp`, `v_team_game`, `v_game` | `game_id`, `team_id`, `player_id`, `side`, `site`, `box_source`, `minutes`, `points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `pf`, `known_at_utc`, `season`, `tip_scheduled_utc`, `game_minutes`, `team_fga`, `team_fta`, `team_tov`, `team_oreb`, `opp_dreb` | The player-game grain. Team-keyed: the row carries totals of the player's team and of the other team, because a player rate divides by them and a binding reads one view. |
| `v_team_game` | team_keyed | team_game | `team_box`, `team_game_pbp`, `events`, `v_game` | `game_id`, `team_id`, `side`, `site`, `opp_team_id`, `box_source`, `win`, `game_minutes`, `possessions`, `opp_possessions`, `points`, `opp_points`, `points_h1`, `points_h2`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `team_tov`, `pf`, `largest_lead`, `opp_fgm`, `opp_fga`, `opp_fg3m`, `opp_fg3a`, `opp_ftm`, `opp_fta`, `opp_oreb`, `opp_dreb`, `opp_ast`, `opp_stl`, `opp_blk`, `opp_tov`, `opp_pf`, `known_at_utc`, `season`, `tip_scheduled_utc`, `possessions_source`, `opp_possessions_source` | The team-game grain: two rows per game, each with its own numbers and the other team's. It is where a side becomes a team, so no metric needs a focus team. |
| `v_game` | grain | game | `games`, `game_gate_results` | `game_id`, `season`, `home_team_id`, `away_team_id`, `neutral_site`, `home_away_source`, `home_score`, `away_score`, `overtime_periods`, `pbp_status`, `lineup_status`, `state_version`, `known_at_utc`, `tip_scheduled_utc` | The game grain: the wide neutral row with both team ids, both scores, the site and the two gate statuses. |
| `v_team_season` | team_keyed | team_season | `v_team_game` | `season`, `team_id`, `games`, `wins`, `game_minutes`, `possessions`, `opp_possessions`, `points`, `opp_points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `pf`, `opp_fgm`, `opp_fga`, `opp_fg3m`, `opp_fg3a`, `opp_ftm`, `opp_fta`, `opp_oreb`, `opp_dreb`, `opp_tov` | The team-season grain, as sums of the team-game components, so a season rate is a ratio of sums and never a mean of game rates. |
| `v_player_season` | grain | player_season | `v_player_game` | `season`, `team_id`, `player_id`, `games`, `minutes`, `points`, `fgm`, `fga`, `fg3m`, `fg3a`, `ftm`, `fta`, `oreb`, `dreb`, `ast`, `stl`, `blk`, `tov`, `pf` | The player-season grain, built like v_team_season. |
| `v_second` | grain | second | `state_second`, `games` | `game_id`, `period`, `game_clock_s`, `score_home`, `score_away`, `margin_home`, `team_in_possession`, `pass`, `state_version`, `known_at_utc` | The second grain, defined now with neutral columns so that state_second has one form when it is built. Not served in 0.1.0. |
| `v_frame` | grain | frame | `state_frame`, `games` | `game_id`, `video_id`, `frame_index`, `period`, `game_clock_s`, `score_home`, `score_away`, `margin_home`, `team_in_possession`, `lineup_home`, `lineup_away`, `pass`, `state_version` | The frame grain, defined now with neutral columns so that state_frame has one form when it is built. Not served in 0.1.0. |

Types, null rules and the definition of every column: `schema/platform_changes.yaml` (proposed, not applied).

**View files.** tools/specgen/platform/sql/views/ (one file per grain view) and tools/specgen/platform/sql/macros/ (the focus table macros). Comment lines at the top of a file, key and value: view (or macro), layer, grain, key, reads, filters (the columns a call may filter by), clock (period column, clock column: a cut inside a game), cut (the tip-time column: a cut over games), gate (the column that holds the game-gate status), served (yes or no), parameters (of a macro). Dialect: DuckDB SQL, kept inside the part SQLite also runs while the shim is the engine: no :: cast, no list or struct function or index, no QUALIFY, no GREATEST or LEAST, no SELECT \*, no quoted name, and every division written CAST(a AS DOUBLE) / b (an integer divided by an integer is a different number in the two engines). query_layer.dialect_problems is the check.

**Columns defined but not served yet:**

| View | Columns | Why |
|---|---|---|
| `v_event` | `player_id_1`, `player_id_2`, `possession_key`, `chance_key` | The stored events hold the players of a row as one list column and no link to the possession; the shim cannot read a list in SQL (proposal PP-QL-8). |
| `v_possession` | `n_oreb`, `end_type` | The possession stage of pbp_versions.py does not write them. |
| `v_chance` | `end_type`, `chance_number` | end_type as v_possession. chance_number is the number of the chance inside its possession; the prototype stores and serves chance_id, the number inside the game. Until 0.1.1 the view served that number under the name chance_number. |
| `v_lineup_stint` | `player_ids`, `off_possessions`, `def_possessions`, `points_for`, `points_against` | The stint stage does not join possessions; the lineup is served as lineup_key. |
| `v_second` | `team_fouls_home`, `team_fouls_away`, `bonus_home`, `bonus_away`, `timeouts_left_home`, `timeouts_left_away` | In the view text; nothing is served until state_second is built. |

**Answer statuses:** `ok`, `below_min_n`, `undefined`, `no_data`, `not_bound`, `stale_binding`.

**The binding of a metric** (tools/specgen/platform/sql/metric_bindings.yaml in the prototype; config/metric_bindings.yaml is the proposed place after the freeze):

| Field | Holds |
|---|---|
| `metric_id` | registry id (M-...) |
| `kind` | count \| ratio \| derived \| custom |
| `grain_base` | the one grain view the components are computed on; a list of two (team_game, player_game) when the same text holds on the team row and on the player row. The grain asked decides which view is read. |
| `row_filter` | optional SQL condition on the rows of the view that are the metric's rows at all |
| `components` | {name: [aggregation, expression]}; aggregation is sum, max, min, count or count_rows; the expression is SQL over columns of the grain view, may name a parameter as \$name, and holds no division |
| `value` | arithmetic (+ - \* / and brackets) over component names, numbers, \$parameters and other metric ids written as m("M-..."); a reference takes the components and the scale of the binding it names, on the same grain view |
| `variants` | {name: {value, and optionally n, scale, unit, note}}: several values under one id; the first is the default. A binding has either value or variants. |
| `n` | the component that is the sample size (attempts, possessions, games, minutes) |
| `n_unit` | unit of n |
| `scale` | multiplier applied last (1, 100) |
| `unit` | unit of the value, as the registry |
| `parameters` | {name: default}; the default equals the registry's parameter entry of the metric where the registry declares one |
| `min_n` | number in n_unit below which status is below_min_n; a map by grain view when the team and the player minimum differ; from the registry's min_sample text |
| `interval` | {method: none \| wilson (with the components that are successes and trials) \| normal_by_game} |
| `regrain` | additive (sum the value) \| ratio_of_sums \| extreme (the largest of the largest) \| none |
| `formula_sha256` | sha256 of the registry's formula text at binding time |
| `reference` | what the prototype compares the value with: a published field (official box) with its decimals, the call that reproduces the publisher's definition when that is not the default, the key of a private L4 result |

**The named list `first_bindings`.** At least first_bindings_min ids of the box and play-by-play tiers, all checked by the L4 reproduction. The prototype may add ids; it may not drop one without writing why.

| Grain | Metric ids |
|---|---|
| `team_game` | `M-SHOOT-002`, `M-SHOOT-003`, `M-SHOOT-004`, `M-SHOOT-005`, `M-SHOOT-006`, `M-SHOOT-007`, `M-SHOOT-008`, `M-SHOOT-009`, `M-SHOOT-010`, `M-SHOOT-011`, `M-SHOOT-012`, `M-SHOOT-016`, `M-SQ-010`, `M-TEFF-002`, `M-TEFF-003`, `M-TEFF-010`, `M-TEFF-018`, `M-TEFF-019`, `M-TEFF-020`, `M-TEFF-031`, `M-TOV-001`, `M-TOV-002`, `M-TOV-003`, `M-TOV-006`, `M-TOV-011`, `M-REB-001`, `M-REB-002`, `M-REB-007`, `M-REB-013`, `M-FOUL-001`, `M-FOUL-063`, `M-FOUL-064`, `M-FOUL-065`, `M-FOUL-068`, `M-PASS-001`, `M-PASS-005`, `M-DEF-003`, `M-DEF-006`, `M-DEF-019`, `M-SIT-015` |
| `player_game` | `M-PROF-013`, `M-IMP-044`, `M-REB-010`, `M-PROF-004` |
| `team_season` | `M-TEFF-043`, `M-TRAT-043` |

**Also bound.** Ids the prototype bound beyond first_bindings (24). All are served and compared like the others. The 28 ids whose text holds on both rows (the counts, the shooting percentages, M-IMP-044, M-PASS-005, M-REB-015, M-SQ-010, M-FOUL-068) are served at team and at player grain from one binding.

| Grain | Metric ids |
|---|---|
| `team_game` | `M-REB-003`, `M-REB-008`, `M-REB-015`, `M-TEFF-028`, `M-TEFF-029`, `M-TEFF-044`, `M-SIT-079`, `M-TOV-004`, `M-TOV-005`, `M-TOV-010`, `M-DEF-001`, `M-DEF-004`, `M-DEF-005`, `M-DEF-007`, `M-FOUL-070`, `M-FOUL-071`, `M-FOUL-072`, `M-FOUL-073`, `M-SQ-026` |
| `player_game` | `M-PROF-001`, `M-PROF-010`, `M-FOUL-002` |
| `event` | `M-SIT-002` |
| `possession` | `M-TEFF-001` |

Ids that hold several values (served through a variant): `M-TEFF-010`, `M-TEFF-018`, `M-TEFF-019`, `M-TEFF-028`, `M-TEFF-029`, `M-TEFF-031`, `M-TEFF-043`, `M-TRAT-043`, `M-SIT-079`, `M-TOV-006`, `M-TOV-010`, `M-PROF-004`, `M-PROF-010`, `M-SIT-002`.

### 5.4 Algorithms

Exact, numbered steps. Open one to read it.

<details><summary><b>ALG-QL-1. Opening a session (binding a snapshot) (8 steps)</b></summary>

1. Input: lake root, as_of_known (UTC or latest), pins (optional {game_id: state_version}), box mode (official_then_fold or fold_only), require_current (yes or no).
2. For every game with a pointer for table games, and every table of the session: read the pointer log. Take the last line whose known_from_utc &lt;= as_of_known (the last line for latest). No line: the table is not bound for the game (nothing of it was known then). In box mode fold_only the official box tables are not bound.
3. A pin replaces the choice for its game, from the pointer logs alone (DD-QL-9): the fold output is the pinned one (its last time current); every table below the fold takes the last output set while that fold output was current; the events take the output current when it was set. A state version or a game the logs do not hold: raise E-NOT-BUILT.
4. With require_current: if a bound output of a stage carries another code version or config hash than the stage has today, raise E-NOT-BUILT naming table and key. Never fall back.
5. Verify that each bound partition has its manifest and its file (else E-NOT-BUILT), that the file's row count equals the manifest's and that the sha256 of the file equals the manifest's file_sha256 (else E-MANIFEST). Without the hash a file changed by hand with its row count kept was served under the old snapshot id (measured before 0.1.1).
6. snapshot_id = sn- id of the sorted list of (table, game_id, pass, output_key). Two sessions that bind the same outputs carry the same id, however they were asked.
7. Create one base view per table over exactly the bound files (a file list, not a wildcard; named columns, so a file written before a column existed gives null there); the catalogue rows of the session (table, game, output key, known_from_utc) as one more base view; then the grain views in file order and the focus table macros, from the SQL text of the repo.
8. Return the session with snapshot_id; every answer of the session carries it.

</details>

<details><summary><b>ALG-QL-2. Compiling a binding to SQL (8 steps)</b></summary>

1. Load the binding; a call on it answers stale_binding when sha256 of the registry's formula text differs from formula_sha256.
2. Pick the grain view: the entry of grain_base from which the grain asked can be reached (event to game; possession and chance to team_game and game; lineup_stint to team_game; team_game to team_season; player_game to player_season). None: refuse.
3. Pick the variant (the first when none is named). Read its value expression. Replace every m("M-...") by the value expression of the binding it names, times that binding's scale, and take over its components and parameters; a reference across grain views, a reference to itself, or one component name with two texts is an error.
4. Keep the components the value and n name. Check every word of a component expression: a column of the grain view, a parameter of the binding or a SQL keyword of a short list; a division in a component is an error.
5. Inner query: SELECT the keys of the grain asked, COUNT(\*), the count of rows left out, the count of rows read from the official box (when the view has box_source) and each component as its aggregation, FROM the grain view, WHERE the row filter of the binding, the gate predicate (the view's gate column is ok or ok_with_gaps, when the view declares one), one optional predicate per filterable column (\$f_col IS NULL OR col = \$f_col) and the optional cut predicates, GROUP BY the keys. The complete-row rule: one condition for the whole text, "every component expression of this text is not null on the row"; every component, the row count included, aggregates only the rows that meet it, and the rows that do not are counted as n_rows_left_out.
6. Outer query: value = scale \* (value expression) with every division written CAST(a AS DOUBLE) / NULLIF(b, 0); n = the n component; every component is returned beside it.
7. A coarser grain than the grain view (game to season) is the same inner query grouped by the coarser keys. regrain = none refuses it.
8. Collapse white space; binding_hash = qs- id of the text. The text depends on (metric, grain, variant) only: keys, filters, parameters and cuts are bound values, not text.

</details>

<details><summary><b>ALG-QL-3. The entry point metric(metric_id, grain, keys, filters, parameters, as_of_event, variant) (6 steps)</b></summary>

1. Look up the binding of metric_id; none: one answer row with status not_bound. Stale: one answer row with status stale_binding.
2. Check that grain is in the fixed list and reachable; fill parameters from the binding defaults; refuse an unknown parameter, variant, key or filter column, a column given both as key and as filter, and a cut the view cannot make (E-AS-OF).
3. Compile (ALG-QL-2) or take the stored text with the same binding_hash; bind keys and filters to \$f\_, parameters to \$p\_, the cut to \$a\_; run it in the session.
4. Add interval and status (ALG-QL-4), unit, the box the rows were read from, registry_version, snapshot_id.
5. lineage_handle = mv- id of (metric_id, binding_hash, grain, the row's keys, filters, parameters, as_of_event, snapshot_id). The variant is in binding_hash.
6. Return the rows. When the caller is a product (a view of the views catalogue, a report), append them to metric_value_log.

</details>

<details><summary><b>ALG-QL-4. n, interval and status of an answer row (5 steps)</b></summary>

1. No row comes back: one answer row with the keys as asked, value null, n null, status no_data. A row on which a component of the text is null is left out of every component and counted (n_rows_left_out); the answer says how many rows it read and how many it left out. No row is left: value null, status no_data. Until 0.1.1 the rule was "null on every row read", so a season rate took the points of a game whose possessions were not served (one team, 119.2 against 116.0).
2. Every component is there and the value is null: a zero denominator. Value null, status undefined.
3. n &lt; min_n: status below_min_n, min_n_met false; the value is still returned.
4. interval none: lo and hi null. wilson (a proportion made / attempts): the Wilson score interval at interval_level, in the unit of the value. normal_by_game (a rate at a grain above the game, over at least normal_by_game_min_games games with a value): with game values x_g and weights n_g, mean m = sum(n_g x_g) / sum(n_g), standard error se = sqrt(sum(n_g (x_g - m)^2) / (sum(n_g) (G - 1))), interval = served value -/+ z se. Fewer games, or the grain of the view itself: method none.
5. Otherwise status ok.

</details>

<details><summary><b>ALG-QL-5. Comparing a served value with its reference (7 steps)</b></summary>

1. The second computation, for every binding, grain and variant: pandas reads the bound Parquet files directly, builds its own team rows and player rows (official box, else the fold of a gate-passing game; the other team beside the row) and holds its own formulas. It calls no view, no binding and no function of the compiler, and it applies the complete-row rule in its own way (it learns which columns one of its formulas reads and blanks the rows that lack one). A value matches within value_abs_tolerance and n within 1e-6; null matches null only.
2. The publisher's numbers, for every binding with a published field, on the rows served from the official box: a counting stat matches when equal; a rate matches within published_half_unit of the last digit shown, and a rate shown as a whole number is read as rounded to one.
3. Where the default call does not match the publisher because the definitions differ, the binding names the call that reproduces the publisher (a parameter or a variant). That call must match; the mismatches of the default call are counted with cause source_definition.
4. The stored L4 values, where a private L4 result holds the same check: the L4 files keep the values without their keys and rounded to l4_stored_decimals, so the served values and the stored ones are compared as two sorted lists.
5. The fold alone against the official box: the counting metrics served in a fold_only session against the default session, per team row and per player row where both exist. A difference is cause box_vs_pbp.
6. Causes: source_definition, box_vs_pbp, binding_fault, unknown. A mismatch of the second computation, or of the publisher's call, is binding_fault or unknown and fails the test.
7. Report per metric: rows compared, matches, mismatches by cause, largest absolute difference.

</details>

<details><summary><b>ALG-QL-6. Coverage of the registry (4 steps)</b></summary>

1. The list: every registry entry with computable_now = yes, counted from the entries (402), by data tier.
2. For each, exactly one class: served (bound, not stale); needs_source_not_held (tier market or external_only, or no input that names a table); bindable_now (every input that names a table and column is a column of a served view); needs_missing_table_or_column (the rest; the tables that are missing are counted).
3. The registry lists the inputs of every variant of a metric, so the test of step 2 is strict. Two numbers say how strict: how many of the served ids it would have called bindable, and how many entries of the last class have every box input served.
4. Report the four counts per tier and the ten most-needed missing tables. The same for the entries with computable_now = after_pbp, as a second table.

</details>

### 5.5 Parameters

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `first_bindings_min` | 40 | metric ids | Enough to cover counts, ratios, derived values, two-team values and three grains. | decision: lead's design of baseline 6 (at least 40 registry metrics by id) |
| `value_abs_tolerance` | 1e-09 | absolute difference | Two correct computations of a ratio of small integers in double precision differ by rounding of the last bits only. | measured: the largest difference between a served value and the second computation is 1.4e-14 over 54,830 rows (results/platform_test/query_layer.json, key reference_check.second_computation) |
| `interval_level` | 0.95 | probability | The level the registry's min_sample texts and R-RR-02 use. | requirement: R-RR-02 (95 % interval) |
| `normal_by_game_min_games` | 5 | games | Below five games a spread between games says little; the registry replaces its planning spread "after 5 games". | config: config/metrics.yaml min_sample texts (the measured spread replaces the planning value after 5 games, R-VA-05) |
| `query_time_budget_s` | 5.0 | s | The budget R-EN-18 gives a common query on a laptop (the clause merged in from R-EN-13). | requirement: R-EN-18 (the 10 most common queries run in under 5 s over two games on a laptop) |
| `parquet_compression` | zstd | codec | Small files and fast decompression; the same codec everywhere keeps file hashes comparable. | published: DuckDB performance guide, file formats (zstd and Snappy decompress fast, gzip is slow), opened 11 Nov 2026 |
| `row_group_max_rows` | 1000000 | rows | One row group per play-by-play partition (a game has about 2,000 segment rows); the cap only matters for frame tables later. | published: DuckDB performance guide (best row-group size 100,000 to 1,000,000 rows), opened 11 Nov 2026 |
| `published_half_unit` | 0.5 | units of the last digit the publisher shows | A correctly rounded number is at most half a unit of its last digit from the exact one. | measured: the largest difference to a published rate is 0.05 where one decimal is shown and 0.5 where a whole number is shown, on 70 team rows and 396 player rows (results/platform_test/query_layer.json, key reference_check.published) |
| `l4_stored_decimals` | 3 | decimals | The private L4 result files keep each reproduced value rounded to three decimals. | measured: read from the four private L4 result files; 15 of 17 checks match all values at this rounding, 2 store the value already rounded to the publisher's whole number (results/platform_test/query_layer.json, key reference_check.l4_stored_values) |

### 5.6 What the prototype measured

| Check | Result |
|---|---|
| Engine | sqlite 3.43.1 (pyarrow reads the Parquet files); DuckDB installed: no. The prepared DuckDB session script has 26 statements and was not executed |
| Lake | 477 partitions for 37 games, 8,582,634 bytes; 477 with a manifest, 0 without a pointer, 477 with equal path and file hash in a second build |
| Served by id | 46 required ids (at least 40): 6,150 answers, 0 not bound or stale. In all 70 ids are bound, 239 SQL texts compiled, 0 failed, 0 stale |
| Second computation | 54,830 of 54,830 served rows equal an independent pandas computation (70 ids, 239 calls; largest difference 1.4e-14) |
| Against the publisher | 12,677 published cells compared: 0 unexplained. The default call differs in 474 rows of 5 ids (M-SHOOT-012, M-TEFF-010, M-TEFF-018, M-TEFF-031, M-TOV-006), all of cause `source_definition`; the call that names the publisher's definition matches every one. Mismatches of cause binding fault or unknown: 0 |
| Stored L4 values | 17 checks against the private L4 reproduction: in 15 every stored value is found at the stored decimals; in the other 2 the stored value is already rounded to a whole number and is found when read as rounded |
| Answers | 54,830 answers, 0 with a null required field; 2,538 zero denominators, 0 not answered `undefined`; by status: 11,514 `below_min_n`, 187 `no_data`, 40,591 `ok`, 2,538 `undefined` |
| Season grain | 6,265 of 6,265 season rows are the ratio of summed game components; in 732 the mean of the game values would be a different number. 0 game answers hold some of their components and not others; 81 season rows leave a game row out because a component is missing on it, and say so on the answer |
| Sessions and versions | one synthetic correction per game, 37 games: the as-of session before equals what was served before in 37; the latest session equals a clean build of the corrected file in 37; a pin to the old state version equals the as-of session in 37; a pin to a version not built raises in 37. 4,546 of 37,820 values changed |
| Same text for every consumer | 6,150 answers asked twice: 6,150 same binding hash, 6,150 same value, 6,150 same lineage handle; 6,150 of 6,150 logged values equal a new query |
| Cuts (as-of event) | halftime margin equals the first-half points in 36 of 36 games; 19 of 19 season rows as of a tip time equal the games before it; 2 of 2 impossible cuts refused |
| Fold alone against the official box | team cells 1,336 of 1,360 equal (24 differ); player cells 6,544 of 6,562 equal (18 differ); 0 answers without a box source |
| Neutrality of the SQL | 253 texts, 0 with a team literal or name |
| Timing | opening a session over all games: 1.16 s median, 1.51 s largest; a call: 5.1 ms median, 83 ms largest over 869 calls; budget 5 s |
| The ten common queries (the Shall timing test of R-EN-18) | 10 queries over 2 games: largest 1.7 ms, 0 over the budget; run by the shim, not by DuckDB |
| Stat corrections against what is served | one correction on each of 37 games: 4,546 served answers changed (418 moved, 4,128 withdrawn), on 3,748 keys; the stat_corrections rows of item 4 hold 163 of those keys, **miss 3,585** and hold **323 keys whose served value did not change**; equal in 9 of 37 games (ACC-DP-PV-9, failed) |

Grain views on the held games:

| View | Rows | Duplicate keys | Null keys | Served |
|---|---:|---:|---:|---|
| `v_chance` | 6,319 | 0 | 0 | yes |
| `v_event` | 17,798 | 0 | 0 | yes |
| `v_frame` | 0 | - | - | defined, not served |
| `v_game` | 37 | 0 | 0 | yes |
| `v_lineup_stint` | 1,938 | 0 | 0 | yes |
| `v_player_game` | 780 | 0 | 0 | yes |
| `v_player_season` | 350 | 0 | 0 | yes |
| `v_possession` | 5,062 | 0 | 0 | yes |
| `v_second` | 0 | - | - | defined, not served |
| `v_team_game` | 74 | 0 | 0 | yes |
| `v_team_season` | 35 | 0 | 0 | yes |

Focus macros: 74 game views and 74 possession views, 0 of 49,310 cells differ from the views of item 1; 0 possession rows served for the 1 game that failed the gate.

Coverage of the metric registry (every entry in exactly one class):

| Registry flag | Data tier | Served | Bindable now | Needs a table or column that does not exist | Needs a source we do not hold |
|---|---|---:|---:|---:|---:|
| computable now = yes | box | 67 | 76 | 163 | 2 |
| computable now = yes | external_only | 0 | 0 | 0 | 10 |
| computable now = yes | market | 0 | 0 | 0 | 63 |
| computable now = yes | pbp | 2 | 0 | 19 | 0 |
| **computable now = yes** | **all (402)** | **69** | **76** | **182** | **75** |
| computable now = after_pbp | box | 0 | 0 | 14 | 0 |
| computable now = after_pbp | external_only | 0 | 0 | 0 | 1 |
| computable now = after_pbp | market | 0 | 0 | 0 | 21 |
| computable now = after_pbp | pbp | 1 | 4 | 406 | 0 |
| **computable now = after_pbp** | **all (447)** | **1** | **4** | **420** | **22** |

Tables the unserved entries need most: `ratings_snapshots` 42; `rosters` 24; `profile_snapshots` 21; `team_game_context` 15; `predictions` 15; `state_second` 14 (flag yes); `shots` 131; `fouls` 87; `state_second` 75; `free_throws` 62; `timeouts` 42; `foul_state` 31 (flag after_pbp). The registry's own count block says 399 entries with the flag yes; counting the entries gives 402.

<details><summary><b>Every bound metric id (70)</b></summary>

| Metric id | Name | List | Rows equal to the second computation | Published cells equal (team, player) |
|---|---|---|---|---|
| `M-DEF-001` | Opponent points per game (scoring defense) | also bound | 109 of 109 | - |
| `M-DEF-003` | Opponent field-goal percentage (FG% defense) | required | 109 of 109 | - |
| `M-DEF-004` | Opponent three-point percentage (3P% defense) | also bound | 109 of 109 | - |
| `M-DEF-005` | Opponent two-point percentage (2P% defense) | also bound | 109 of 109 | - |
| `M-DEF-006` | Opponent effective field-goal percentage (eFG% defense) | required | 109 of 109 | - |
| `M-DEF-007` | Opponent true-shooting percentage allowed | also bound | 109 of 109 | - |
| `M-DEF-019` | Blocks | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-FOUL-001` | Personal fouls committed | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-FOUL-002` | Fouls committed per 40 minutes | also bound | 1,130 of 1,130 | - |
| `M-FOUL-063` | Free throws made | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-FOUL-064` | Free throws attempted | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-FOUL-065` | Free-throw percentage | required | 1,239 of 1,239 | player: 183 of 183; team: 70 of 70 |
| `M-FOUL-068` | Free-throw attempt rate (FTA/FGA) | required | 1,239 of 1,239 | player: 338 of 338; team: 70 of 70 |
| `M-FOUL-070` | Opponent free-throw attempt rate (defensive FTr) | also bound | 109 of 109 | - |
| `M-FOUL-071` | Opponent free-throw attempts conceded | also bound | 109 of 109 | - |
| `M-FOUL-072` | Opponent free throws made / FT points conceded | also bound | 109 of 109 | - |
| `M-FOUL-073` | Opponent free-throw percentage | also bound | 109 of 109 | - |
| `M-IMP-044` | Game Score (Hollinger) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-PASS-001` | Assists | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-PASS-005` | Assist-to-turnover ratio | required | 1,239 of 1,239 | player: 210 of 210 |
| `M-PROF-001` | Games played (GP) | also bound | 1,130 of 1,130 | - |
| `M-PROF-004` | Minutes played (MP) and minutes per game | required | 2,260 of 2,260 | player: 396 of 396 |
| `M-PROF-010` | Season counting totals | also bound | 7,910 of 7,910 | - |
| `M-PROF-013` | Usage rate (USG%, possessions used while on court) | required | 1,130 of 1,130 | player: 305 of 305 |
| `M-REB-001` | Offensive rebounds (ORB) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-REB-002` | Defensive rebounds (DRB) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-REB-003` | Total rebounds (TRB) | also bound | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-REB-007` | Offensive rebound percentage (team) | required | 109 of 109 | - |
| `M-REB-008` | Defensive rebound percentage (team) | also bound | 109 of 109 | - |
| `M-REB-010` | Player offensive rebound percentage | required | 1,130 of 1,130 | - |
| `M-REB-013` | Rebound margin | required | 109 of 109 | - |
| `M-REB-015` | Offensive share of own rebounds (CBBD offensiveReboundPct) | also bound | 1,239 of 1,239 | player: 307 of 307; team: 70 of 70 |
| `M-SHOOT-002` | Field goals made (FGM) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-003` | Field goal attempts (FGA) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-004` | Field goal percentage (FG%) | required | 1,239 of 1,239 | player: 338 of 338; team: 70 of 70 |
| `M-SHOOT-005` | Two-point field goals made (2PM) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-006` | Two-point field goal attempts (2PA) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-007` | Two-point field goal percentage (2P%) | required | 1,239 of 1,239 | player: 306 of 306; team: 70 of 70 |
| `M-SHOOT-008` | Three-point field goals made (3PM) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-009` | Three-point field goal attempts (3PA) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SHOOT-010` | Three-point field goal percentage (3P%) | required | 1,239 of 1,239 | player: 248 of 248; team: 70 of 70 |
| `M-SHOOT-011` | Effective field goal percentage (eFG%) | required | 1,239 of 1,239 | player: 338 of 338; team: 70 of 70 |
| `M-SHOOT-012` | True shooting percentage (TS%) | required | 1,239 of 1,239 | player: 340 of 340 by parameters ts_fta_coefficient: 0.44; team: 70 of 70 by parameters ts_fta_coefficient: 0.44 |
| `M-SHOOT-016` | Points (PTS) | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-SIT-002` | Score margin (score state) | also bound | 108 of 108 | - |
| `M-SIT-015` | Largest lead | required | 109 of 109 | team: 70 of 70 |
| `M-SIT-079` | Home, away and neutral record and splits | also bound | 327 of 327 | - |
| `M-SQ-010` | Three-point attempt rate | required | 1,239 of 1,239 | - |
| `M-SQ-026` | Blocked-shot rate (offense) | also bound | 109 of 109 | - |
| `M-TEFF-001` | Possessions (counted, our definition) | also bound | 108 of 108 | - |
| `M-TEFF-002` | Box-score possession estimate (single team) | required | 109 of 109 | - |
| `M-TEFF-003` | Two-team averaged possession estimate (game possessions) | required | 109 of 109 | - |
| `M-TEFF-010` | Tempo / pace (raw possessions per 40 minutes) | required | 327 of 327 | team: 70 of 70 by variant source_possessions |
| `M-TEFF-018` | Offensive efficiency (points per possession / offensive rating) | required | 218 of 218 | team: 70 of 70 by variant source_possessions |
| `M-TEFF-019` | Defensive efficiency (points allowed per possession / defensive rating) | required | 218 of 218 | - |
| `M-TEFF-020` | Net rating (raw efficiency margin) | required | 109 of 109 | - |
| `M-TEFF-028` | Four factors: effective field-goal percentage (team, offense and defense) | also bound | 218 of 218 | - |
| `M-TEFF-029` | Four factors: turnover rate (team, offense and defense) | also bound | 218 of 218 | - |
| `M-TEFF-031` | Four factors: free-throw rate (team, offense and defense) | required | 218 of 218 | team: 70 of 70 by variant fta_rate |
| `M-TEFF-043` | Points per game and opponent points per game | required | 218 of 218 | - |
| `M-TEFF-044` | Scoring margin and per-game stat differentials | also bound | 109 of 109 | - |
| `M-TOV-001` | Turnovers | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-TOV-002` | Team turnovers (not charged to a player) | required | 109 of 109 | team: 70 of 70 |
| `M-TOV-003` | Steals | required | 1,239 of 1,239 | player: 396 of 396; team: 70 of 70 |
| `M-TOV-004` | Opponent turnovers (turnovers forced) | also bound | 109 of 109 | - |
| `M-TOV-005` | Opponent steals (stolen possessions, steals allowed) | also bound | 109 of 109 | - |
| `M-TOV-006` | Turnover percentage (team, per possession) | required | 218 of 218 | team: 70 of 70 by variant source_possessions |
| `M-TOV-010` | Opponent turnover percentage (forced turnover rate) | also bound | 218 of 218 | - |
| `M-TOV-011` | Turnover margin | required | 109 of 109 | - |
| `M-TRAT-043` | Won-lost record and winning percentage | required | 327 of 327 | - |

</details>

### 5.7 Acceptance

| Acceptance row | Metric | Scope | Threshold | Status | Measured, or why not | Results | On fail |
|---|---|---|---|---|---|---|---|
| ACC-DP-QL-1 | metric ids of first_bindings answered through the entry point with status ok or a stated status on every held game | first_bindings (at least first_bindings_min ids) | all ids; 0 answers not_bound or stale_binding | met | 46 ids, 6,150 answers: 5,054 ok, 1,038 below the minimum n, 58 no_data, 0 not bound, 0 stale. 44 game-grain ids answer 36 or 37 of 37 games (the game that failed the gate has no fold-counted possessions). | `results/platform_test/query_layer.json#served` | binding missing or stale |
| ACC-DP-QL-2 | rows compared with a reference: matches, mismatches by cause | every binding, grain and variant x held games x teams or players | 0 mismatches of cause binding_fault or unknown; counting stats from the official box 100 % equal | met | 54,830 of 54,830 rows equal the second computation (70 ids, 239 calls, largest difference 1.4e-14). Published: 20 counting ids equal on every official row (70 of 70 team rows, 396 of 396 player rows); 15 rates within half a unit of the last digit on every published row; 12,677 published cells, 0 unexplained. 474 rows of the default call differ from the publisher by definition (source_definition) in 5 ids; the call that names the publisher's definition matches 70 of 70 team rows in each and 340 of 340 player rows. Stored L4 values: 17 checks; in 15 every stored value is found at three decimals, in 2 the stored value is already rounded to the publisher's whole number. | `results/platform_test/query_layer.json#reference_check` | binding fault - fix the binding; unknown - find the cause before the row counts |
| ACC-DP-QL-3 | partitions with a manifest; (table, game, pass) with a pointer; partitions with equal file hash in two builds | the prototype lake | 100 %, 100 %, 100 % | met | 477 partitions of 13 tables (8.6 MB): 477 with a manifest whose row count and file hash equal the file, 0 without a pointer, 477 with equal path and file hash in a second build into an empty folder. | `results/platform_test/query_layer.json#lake` | writer defect (rule X-1) |
| ACC-DP-QL-4 | duplicate keys per grain view; view rows minus table rows; cells of the focus macros that differ from the focus views of item 1; rows a focus macro serves of a game that failed the gate | the nine served views on every held game | 0, 0, 0 and 0 | met | 9 served views: 0 duplicate keys, 0 null keys, 0 rows off (17,798 events, 5,062 possessions, 6,319 chances, 1,938 stints, 74 team-game rows, 780 player-game rows, 37 games). 148 focus views, 0 of 49,310 cells differ; 0 possession rows served by the macro for the game that failed the gate (131 for each of its two teams before 0.1.1). | `results/platform_test/query_layer.json#views` | view defect |
| ACC-DP-QL-5 | bindings that compile with a matching formula hash; ratio bindings whose season components equal the summed game components; game answers that hold some of their components and not others | every binding of the prototype | all, all and 0 | met | 70 bindings, 239 texts compiled, 0 stale, 0 texts outside the shared dialect. 6,265 of 6,265 season rows equal the summed game components; in 732 of them the mean of the game values would give another number. 0 game answers hold some components and not others (before the complete-row rule: the team of the failed game with an official box held its points and no possessions); 81 season rows leave a game row out because a component is missing on it, and say so (n_rows_left_out). | `results/platform_test/query_layer.json#bindings` | binding or compiler defect |
| ACC-DP-QL-6 | answer rows with a null required field; zero-denominator cases not answered undefined; empty cases not answered no_data | every answer of the prototype run and the synthetic cases | 0, 0 and 0 | met | 54,830 answers: 0 null required fields; 2,538 zero denominators, all undefined; 187 no_data; 0 null values with status ok; 231 answers leave a row out, 44 of them with a value. The made-up cases are in tests/platform/test_query_layer.py. | `results/platform_test/query_layer.json#answers` | entry-point defect |
| ACC-DP-QL-7 | sessions before and after a correction: as of before = the values served before; latest = a clean build of the corrected file; different snapshot ids; a pin to the old state version = the as-of session; a pin to a version not built and a pin whose output below the fold is gone raise | one synthetic correction on every held game, the eight kinds in turn | every check in every game | met | 37 of 37 games in each of the six checks; latest files equal the clean build in 37 of 37. 4,546 of 37,820 values moved; 25 games have a moved value, 12 corrections move no served value. | `results/platform_test/query_layer.json#sessions` | session defect |
| ACC-DP-QL-8 | registry metrics with computable_now = yes: served, bindable now, needing a missing table or column, needing a source we do not hold - by tier | the 402 entries; second table for after_pbp | every entry is in exactly one of the four counts | met | 402 entries: 69 served, 76 bindable now by the strict test, 182 need a table or column the lake does not have (75 of them have every box input served), 75 need a source we do not hold. The strict test would have called 15 of the 69 served ids bindable. after_pbp, 447 entries: 1 served, 4 bindable, 420 need a table (shots 131, fouls 87, state_second 75), 22 a source. Seven entries moved from needing a column to bindable in 0.1.1, and one of the after_pbp list: the views now serve possession_id and chance_id under the names of schema/tables, which those entries name as inputs. | `results/platform_test/query_layer.json#coverage` | coverage count defect |
| ACC-DP-QL-9 | team-id literals and team names in the SQL text of views, macros and compiled bindings | tools/specgen/platform/sql/ and every compiled text | 0 | met | 253 texts (11 views, 2 macros, 239 compiled texts, the binding file): 0 team-id columns compared with a literal, 0 programme words, 0 held team names. | `results/platform_test/query_layer.json#neutrality` | a hard-wired team - remove it |
| ACC-DP-QL-10 | time of a metric call and of opening a session | first_bindings over the held games | median and largest &lt;= query_time_budget_s (reported; a Should row) | met | Opening a session over 37 games: median 1.16 s, largest 1.51 s (every bound file is hashed against its manifest since 0.1.1; 0.32 s median before). A call over all rows: median 0.005 s, largest 0.03 s. One team, one season: median 0.004 s. The largest time of any of the 869 calls of the run: 0.08 s. The opening maximum and the call maximum are two numbers; until 0.1.1 the results file gave the opening maximum as the largest call. All on the shim, on a laptop shared with other runs; DuckDB is not timed. | `results/platform_test/query_layer.json#timing` | reported; look at the view that is slow |
| ACC-DP-QL-15 | time of each of the ten common queries over two games | schemas.common_queries on a lake of two held games, on the laptop, run by the shim | each &lt;= query_time_budget_s (a Shall test of R-EN-18) | met | ten queries over a lake of two held games: the slowest takes 0.002 s (points of every player), 0 over the budget of 5 s; every query returns rows; the four SQL texts are inside the shared dialect. Run by the shim, not by DuckDB (ACC-DP-QL-11). Three of the seven queries the live text names by example are not among the ten: the lake has no table for them. | `results/platform_test/query_layer.json#timing.common_queries_two_games` | look at the view that is slow |
| ACC-DP-QL-11 | the prototype's SQL run by DuckDB itself | every view and binding | the same values as the shim | not yet testable | DuckDB is not installed in the test environment (import fails, 20 Nov). The SQL text is run by SQLite through the shim and is checked to stay inside the dialect both share. The script DuckDB would run for a session is written by query_layer.py --emit-duckdb and has never been executed; OQ-DP-QL-1. | - | dialect fault in the SQL text |
| ACC-DP-QL-12 | a second consumer on its own session: same binding_hash, same value, same lineage_handle; values a product showed (metric_value_log) equal to the same query asked again | first_bindings over the held games | all answers | met | 6,150 answers asked twice: 6,150 same text, same value and same handle; 6,150 of 6,150 logged values equal a new query. | `results/platform_test/query_layer.json#same_text` | two consumers can see two numbers - entry-point defect |
| ACC-DP-QL-13 | a cut inside a game (halftime margin against the first-half points of the score track); a cut over games (a season value as of a tip time against the games before it); cuts a view cannot make | every held game that passed the gate; every team and season | equal in every game and every season row; every impossible cut refused | met | Halftime margin equal in 36 of 36 games, final margin in 36 of 36. 19 of 19 season rows as of the median tip time equal the 18 games before it. 2 of 2 impossible cuts refused. | `results/platform_test/query_layer.json#as_of_event` | cut predicate defect |
| ACC-DP-QL-14 | counting metrics served from the fold alone against the official box, per team cell and per player cell where both exist; answers that do not say which box they read | 20 counting ids on 68 team rows and 17 on 386 player rows (the game that failed the gate has no fold row) | every difference counted per metric with cause box_vs_pbp; 0 answers without a box source | met | Team cells: 1,336 of 1,360 equal. 18 of 20 ids equal on every row; assists differ in 23 of 68 rows (largest 3), fouls in 1 of 68. Player cells: 6,544 of 6,562 equal; assists differ in 18 of 386 rows. 0 answers without a box source. | `results/platform_test/query_layer.json#fold_vs_official` | a difference that is not listed - find it; a missing source - entry-point defect |

### 5.8 The prototype

- **Tool:** `tools/specgen/platform/query_layer.py (with tools/specgen/platform/sql/)`. **Results:** `results/platform_test/query_layer.json`. Status: run.
- **Run again:** `python tools/specgen/platform/query_layer.py --check` runs the prototype on the private data and compares with the results file (times left out).
- **Engine:** SQLite 3.43 through a shim (pyarrow reads the Parquet files). DuckDB is not installed. The shim loads a base view from its files, writes \$name as :name and runs a table macro as its body; the SQL text is the repo's.
- **Private outputs:** The lake of the 37 held games under the private scratch of label ev-query_layer: 477 partitions, 8.6 MB, with catalogue, pointer logs, one run record per stage run and the metric value log of the run.

What the prototype proved:

- One entry point serves 70 registry ids by id (46 of first_bindings and 24 more) from 239 compiled SQL texts over 9 grain views, on 37 games: 54,830 answers, each with value, n, status, box source, binding hash, snapshot id and lineage handle.
- Every served value equals a second computation in pandas that shares no code with the views or the compiler: 54,830 of 54,830 rows, largest difference 1.4e-14.
- Against the publisher: 20 counting ids equal on every official row; 15 rates within half a unit of the last digit shown (12,677 published cells). Five ids differ from the publisher by definition in 474 rows of the default call (the registry's free-throw coefficient 0.475 against 0.44; possessions counted by the fold against the publisher's stored count; made against attempted free throws per try); the variant or parameter that names the publisher's definition matches every published row.
- A rate is written once and is right at every grain: 6,265 season rows equal the ratio of the summed game components; the mean of the game values would be another number in 732 of them.
- The lake is plain Parquet with a manifest per partition and a pointer log: 477 partitions, two builds into empty folders give 477 equal files.
- A session names what it read: as of a time before a synthetic correction it serves the old values, as latest the values of a clean build of the corrected file, on 37 of 37 games; a pin to a version that is not built raises.
- Any game from play-by-play alone: in a session without the official box the fold serves 72 team rows and 770 player rows; 18 of 20 counting ids equal the official box on every row, assists and fouls do not.
- Cuts: the margin at halftime, read from the event view with a cut inside the game, equals the first-half points in 36 of 36 games; a season value as of a tip time equals the games before it.
- The registry can be bound now for 69 of its 402 computable-now entries, at least 76 more by a strict test and up to 75 beyond that in their box form; 75 need a source we do not hold.
- Review loop 1 (2 Dec): a rate reads numerator and denominator from the same rows (0 game answers with some components and not others; 81 season rows leave a game row out and say so); the focus macro serves 0 rows of the game that failed the gate; a bound file that does not hash to its manifest stops the session; each of the ten common queries of R-EN-18 runs in under 0.01 s over two games on the shim.
- Not proven, and measured: stat_corrections is not what this layer serves. On one correction per game 4,546 served answers changed (418 moved, 4,128 withdrawn because the corrected version failed the gate) on 3,748 keys; the rows the stage of item 4 wrote hold 163 of those keys, miss 3,585 and hold 323 keys whose served value did not change (ACC-DP-PV-9).
- Not proven: that DuckDB runs the same text. Every text is run by SQLite and kept inside the shared dialect; the DuckDB script of a session is written and never executed.

### 5.9 Proposals this item wrote against other files

| Proposal | Against | Change | Why, or the fault | Evidence | What the integration did with it |
|---|---|---|---|---|---|
| PP-QL-1 | schema/platform_changes.yaml, view v_team_game | Four more columns; the view also reads events (the score track) and v_game. | A season grain groups by season and a cut over games filters by tip time, and a binding reads one view. The publisher's possessions are needed to serve the publisher's form of a rate and to prove why the default differs. | measured: 6,265 season rows and 19 cut rows served from the one view; 158 default-call rows of three ids explained by the publisher's possessions (results/platform_test/query_layer.json, key reference_check.published) | applied: the four columns are in view v_team_game of the change set and in query_layer.schemas.views |
| PP-QL-2 | schema/platform_changes.yaml, view v_player_game | Eight more columns, and layer team_keyed in place of grain (the row holds numbers of the other team). | A player rate divides by totals of the player's team and of the other team and by the length of the game; with one view per binding the row must carry them. | measured: the usage rate equals the publisher on 305 of 305 player rows and the stored L4 values on 396 of 396 (results/platform_test/query_layer.json, key reference_check.published) | applied: the eight columns are in view v_player_game of the change set, now layer team_keyed |
| PP-QL-3 | schema/platform_changes.yaml, view v_game | One more column. | The team and player views take the tip time from the game row. | definition: needed by the cut over games of N-EN-31 | applied: the column is in view v_game of the change set |
| PP-QL-4 | schema/platform_changes.yaml, views v_event, v_possession, v_chance, v_lineup_stint | One more column: the gate status of the game. | The compiler adds the gate predicate from it (DD-QL-8); the row stays in the view. | measured: the game that failed the gate answers no_data for every fold-derived id and is served from the official box for the rest (results/platform_test/query_layer.json, the per-game block of key games) | applied: the column is in the four views of the change set (rule X-16) |
| PP-QL-5 | lineage.stage_graph (item 3) | The stages possessions_chances and lineup_stints are code of pbp_versions.py, not of query_layer.py. box_from_pbp is code of query_layer.py and reads events, lineup_stints and possessions. games, team_box and player_box are written by three ingest stages (games_ingest, team_box_ingest, player_box_ingest), not listed as bare sources. game_gate reads events. | The graph should say what ran. | definition: the stage table of tools/specgen/platform/query_layer.py | applied: by item 3; lineage.stage_graph equals the code (ACC-DP-LN-3) |
| PP-QL-6 | schema/platform_changes.yaml, table metric_value_log; cross_item.ids.lineage_handle | One more column of the log: variant. The lineage handle needs no change (the variant is in binding_hash). | A person reading the log should see which of the values under an id was shown. | measured: 14 of the 70 bound ids hold more than one value (schemas.also_bound.several_values_under_one_id) | applied: column variant of metric_value_log in the change set; the log of the prototype writes it since the integration |
| PP-QL-7 | schema/platform_changes.yaml, table player_game_pbp, column seconds_played | The stored column keeps the seconds; the view serves minutes as null when the game's lineups did not pass the gate. | A box stage that nulls the column would have to read the gate result, and the correction test of item 4 reads the stored seconds. | measured: 16 player rows served with null minutes, 0 stored rows changed | applied: the definition of the stored column in the change set; the view nulls the minutes |
| PP-QL-8 | schema/tables/events.yaml and the events stage of pbp_versions.py | Scalar columns for the first two players of a row and a link from an event to its possession and chance. | Four columns of v_event cannot be served from a list column and without the link; every metric that needs a shooter or a possession per event waits on it. | measured: 131 after-play-by-play entries of the registry name table shots first among the missing tables (results/platform_test/query_layer.json, key coverage.computable_now_after_pbp) | in_change_set: column_redefinitions (events.player_id_1, events.possession_id). The players become scalar columns written by the events stage; the possession link is served by v_event and never written back (rule X-15). |
| PP-QL-9 | tools/specgen/platform/dplib.py (LICENSED_KEYS, assert_public_safe) | Take the common words rows, text, team, body and plays out of the forbidden keys of a results file, or scope them to the shapes of the private files. Exempt hash-prefixed ids from the rule against 9 digits in a row, or say that a results file holds no hash. | A results file cannot name a count "rows"; a hex hash holds 9 digits in a row often enough to fail a run at random. | definition: this prototype renamed its keys to n_rows and writes no hash to the results file | declined: the guard stays strict. Rule X-10 now says that a results file holds no hash and no id and names a count n\_&lt;thing>; the four results files comply. |
| PP-QL-10 | config/metrics.yaml (registry owner) | One value per id, or a declared list of the values under an id; a parameter entry for the free-throw coefficient of M-DEF-007 (it is in the formula text only); the count block (399 computable now) corrected to 402; a mark on each input that says which variant needs it. | The query layer serves the registry as it is, with variants; each of these would remove a guess. | measured: results/platform_test/query_layer.json, keys bindings and coverage | follow_up: FU-1 of the change set (registry owner) |
| PP-QL-11 | tools/specgen/platform/pbp_versions.py (metric values of the re-score) | Replace the stand-in bindings of the re-score by calls of the entry point of this item. Until then the query-layer half of the correction proof is ACC-DP-QL-7. | Check (a) of item 4 ran on stand-in formulas; the same check on the real texts holds in 37 of 37 games here, at the level of sessions. | measured: results/platform_test/query_layer.json, key sessions | follow_up: FU-2 of the change set. The real code of items 2 and 3 is checked against a build from nothing by ACC-DP-QL-7 (37 games) and ACC-DP-LN-4 (477 of 477 partitions after each of 5 changes). |

## 6. Item 3. Row lineage

**The ask.** Row lineage (Aldemir, 19 Oct): from any number back to the rows, files, config and code it came from.

- **Now exact.** A stage graph with declared reads. A run record per stage execution. A lineage class per table (file, key, range, rule, partition). Ids made from content. Resolution inside a snapshot. The trace from a served value to raw play rows.
- **Proved.** 1,841 of 1,841 sampled rows (1 % of each of 18 tables) resolve to input files, input rows, config hash and code version; 880 of 880 partitions are byte-equal in two builds.
- **Open.** Lineage costs 28.8 % of the partition bytes against a planned 20 % (ACC-DP-LN-9), and chains reach 6 to 8 hops against the 5 of R-DQ-04 (ACC-DP-LN-10). Both wait on a decision.
- **Live rows sharpened or split:** R-EN-19, R-DQ-04, R-EN-09, R-RR-01.

### 6.1 Requirement rows

In the format of the live requirements, ready to paste. The last column is the inbox reference.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
|---|---|---|---|---|---|---|---|
| R-EN-19 | Shall | **Priority.** Lineage resolves for every output row, inside one snapshot: to its partition (the file hashes to what its manifest says) and to a run record that gave that partition from the partitions the snapshot binds; to the code version and the config hash of that run, each of which opens to the files and the values behind it; to its input rows by the lineage class of its table (ALG-LN-2); and down to a raw row at its address in a raw file whose bytes hash to what its pull row says. It is stored per partition, and per row only as the key columns of its class. | manifests, run records, version documents, key columns, the resolver | count; hops | Frame and second tables are class partition: a row resolves to its whole input partitions, not to single rows (R-DQ-04). A column whose value is carried in from before the row (a score at the start, an ordinal, the side when the opening transition does not set it) resolves to the earlier rows of the game. A count of 0 resolves to the partition it was counted over. A transition the fold infers with no play row behind it resolves to the game row. | For a random lineage_sample_share of the rows of every table the stage graph writes (at least lineage_sample_min_rows per table): 100 % resolve, with every file hash on the way computed again from the bytes. The same sample from the snapshots before a correction: 100 % resolve and none reaches the pull of the correction. | 013 (sharpens R-EN-19) |
| N-EN-33 | Shall | Stages are declared as one graph: per stage its id, the tables it reads, the tables it writes, its lineage class, the config keys and the code files it reads. The graph has no cycle and every table has one writer. The declaration is the one the code runs with. Every repo file a stage can reach is declared, and every config key it reads is declared. | the stage graph (lineage.stage_graph here; config/pipeline.yaml after the freeze); the two declaration checks | n/a | A served value is a query, not a stage run: metric_serving is in the graph for its reads; its record is the log of served values. | Cycle and one-writer checks pass. The graph of the pack equals the stage table of the code. A walk of the names a stage's functions use reaches no repo file the stage does not declare. A recorder on the config finds no key read that is not declared. Changing a config key or a code file re-runs exactly the stages that declare it and the stages below whose input slices changed, and the current outputs then equal a build from nothing under the same change. | 013 (splits R-EN-19) |
| N-RR-11 | Shall | Every execution of a stage writes one run record: run id, stage, game, status (ok, failed, skipped_cached), start, end, duration, cost (processor seconds, GPU seconds, external calls, money), code version, config hash, the commit and how many declared files are not at it, every input with its key, its kind, the partition or raw file it was read from and its row count, every output with its key, row count, bytes and hashes, and break counts. One file per run, written also when the run fails. A code version and a config hash each open to one stored document: the declared files with their hashes, the declared config values. | stage_runs (one JSON file per run); one version document per code version and per config hash | s; count; bytes; \$ | A public copy of a run record holds counts only (the house style of the markets run record). A run from files that are in no commit is recorded as such (DD-LN-14). | Every stage execution of the prototype has a record with every field, the registration of a raw file, the diff and the change sets included. Every version id opens to parts that give the id again. A forced failure leaves a record with status failed. The sum of the durations is within run_time_tolerance_share of the wall time of the first build. | 013 (splits R-EN-19) |
| N-EN-35 | Shall | The current pointers of one game move together. A pipeline run for a game appends its pointer lines when its last stage has succeeded. A run that fails appends none: the snapshot served before is the one still served, and no snapshot mixes the outputs of two versions. | the pointer log; the runner | count | none | A correction whose fold is made to raise: 0 pointer lines added, the bound outputs before and after are equal, the raw pull is kept. A snapshot built by hand from the events of one version and the fold of another does not resolve. | 013 (new) |
| R-EN-11 | Shall | Every id follows the one id table (cross_item.ids; R-EN-11 with the clause the live text merged into it from R-EN-17): a play-by-play event from the source's own play id; a derived row from the event or transition that opened it; versions and keys from content. No id holds a run number, a wall time, a clock or an ordinal. Rebuilding into an empty lake gives byte-identical partitions. A second run over a built lake writes no file; planned from the run records it reads no partition (ALG-LN-1 step 2). | ids of every table; the rebuild check; the planned second run | count; share | run_id is the one id that is not content-derived; it is never written into a row of a content partition (rule X-1). | Two builds of the prototype lake into two empty folders: 0 duplicate keys, equal file hash on 100 % of content partitions. A second run over a built lake writes 0 files, skips every stage and takes less than skip_time_share of the first run. | 013 (sharpens R-EN-11) |
| N-DQ-21 | Shall | A changed input is found. Verifying the lake computes again the hash of every file a pull row or a manifest names; a mismatch names the file. The partitions that rest on the file are flagged by rule: a partition is flagged when every run that gave it read a flagged input (ALG-LN-4). A partition that a run of another version also gave, from inputs that are not flagged, is not flagged. | the verify command and its report | count | A partition is never opened when its file does not hash to what its manifest says; a row above it fails with the name of that partition. | Change one bit of one stored raw file, of one received body, of one partition file: exactly one hash mismatch, the changed file. For a raw file the flagged set equals what the snapshots of that pull bind and no snapshot of another pull of the game binds, plus the diff and the change sets of the correction. Nothing of another game is flagged. | 013 (new) |
| N-AS-13 | Shall | A served metric value explains itself. From its lineage_handle the platform returns the binding text, the snapshot, the grain rows that were aggregated, the stored rows behind each component, the events and transitions behind those and the raw rows behind those, with the code version and the config hash of every table read (ALG-LN-5). A snapshot id opens to the outputs it stands for. | the "why is this number" trace; the snapshot log | n/a | Play text is licensed: a public trace shows counts, or the made-up text of a made-up game. A value served from the official box ends at its row of the box file, not at play rows. The rows a value is conditioned on (the game row, the gate row) are shown apart from the rows that give its number. | For three values of one held game served from the fold alone (a team count, a team ratio, a player count): the trace reaches raw play rows, and per component the rows reached are the rows a count written against the raw file gives. One value served from the official box ends at the number in the box file. | 013 (splits R-AS-02) |
| N-EN-34 | Should | The cost of lineage is measured: bytes of key columns, manifests and run records per output row, per table, and as a share of the partition bytes. | the overhead table | bytes per row; share | none | Overhead reported per table and per key column; total at most lineage_overhead_cap_share of the partition bytes of the current snapshot. | 013 (new) |

| Row | Test data | Acceptance rows |
|---|---|---|
| R-EN-19 | the prototype lake of the 37 held games with one synthetic correction each: 18 tables, 160,378 rows | ACC-DP-LN-1 (met), ACC-DP-LN-2 (met), ACC-DP-LN-10 (**failed**) |
| N-EN-33 | the stage graph; the prototype lake; five changes (ALG-LN-8) | ACC-DP-LN-3 (met), ACC-DP-LN-4 (met) |
| N-RR-11 | the prototype run on the 37 held games: 1,542 stage executions | ACC-DP-LN-5 (met) |
| N-EN-35 | one held game; the two hand-built games of the tests | ACC-DP-LN-5 (met) |
| R-EN-11 | the prototype lake of the 37 held games with the corrections: 880 content partitions | ACC-DP-LN-6 (met) |
| N-DQ-21 | a copy of the prototype lake; tamper_trials trials of each of the three kinds | ACC-DP-LN-7 (met) |
| N-AS-13 | one held game; M-SHOOT-003 and M-SHOOT-011 of one team, M-SHOOT-002 of one player | ACC-DP-LN-8 (met) |
| N-EN-34 | the prototype lake: 477 partitions of the current snapshot, 143,681 rows | ACC-DP-LN-9 (**failed**) |

### 6.2 Design decisions

| Decision | Question | Choice | Why |
|---|---|---|---|
| DD-LN-1 | At what grain is lineage stored? | Per partition for every table; per row only the key columns of the table's lineage class (file, key, range, rule, partition). Everything else is resolved. | Resolves contradiction C1: resolved for every row, stored where it costs least. |
| DD-LN-2 | What may a row of a content partition carry about the run that wrote it? | Nothing: no run id, no time. The manifest names the first run; a later run that finds the key logs skipped_cached. | Rule X-1. Measured: 880 of 880 partitions equal in two builds. |
| DD-LN-3 | What are the input keys of a stage? | The content hash of each slice the stage declares: the columns (and dimensions) it reads, rows sorted by key. | A stage re-runs only when something it reads changed; "untouched" is proven by an equal key, not argued. |
| DD-LN-4 | What is hashed as the config of a stage? | The parsed values of the keys the stage declares. | R-EN-16: a changed config value re-runs only the dependent stages. Measured: a comment in both harness configs and a changed key no stage declares run 0 of 329 stages. The guard against an undeclared read is the recorder of ALG-LN-8; it found one (the gate folds the game again and did not declare the fold's config). |
| DD-LN-5 | What is the code version of a stage? | The hashes of the code files the stage declares plus the hash of the lockfile; the git commit is stored as information. | Only the stages whose code changed re-run. The risk is an undeclared file. The byte-identical rebuild cannot see it (both builds use the same code); the walk of ALG-LN-8 can, and found one in 10 of 13 stages. |
| DD-LN-6 | Which lineage standard or tool? | Our own JSON run records with the nouns of OpenLineage (job = stage, run, input and output datasets with a version). | Exportable later, nothing to operate now. |
| DD-LN-7 | Which rows does a range name? | The rows of the stage's declared slice from the from key to the to key, both included. | Measured: with the closed range the rule and the brute-force list agree on 13,322 of 13,322 rows of the three range tables. |
| DD-LN-8 | At which grain does a rule name its inputs? | Per output column: the events that credit that stat to the row's side (and player), the possessions of the side, the stints that hold the player. | A trace asks about one number, and a number is one column. Measured: 13,093 cells of the two box tables, each equal to the brute-force list (148 more are an extreme or a length, fed by every event). |
| DD-LN-9 | Where are the input rows of a row read when two versions share a partition? | In the partitions the snapshot binds; a run record must say that the stage gave this output from them. | Lineage is a property of a row in a snapshot, not of a file. The run records, skipped runs included, hold every (inputs, output) pair. |
| DD-LN-10 | Which partitions rest on a changed file? | A partition is flagged when every run that gave it read a flagged input. | A partition that a second run reached from clean inputs is what those inputs give: its key says so. |
| DD-LN-11 | How does a second run find that nothing is to do? | A stage is up to date when a run record with today's code version and config hash names, as its inputs, exactly the partitions that are current. No data is read. | A slice hash is a function of the partition it is cut from and of the code that cuts it; both are named in the run record. |
| DD-LN-12 | When does the current pointer move? | The pointer lines of one game's run are appended together when its last stage has succeeded. | Measured: a forced failure in the fold of a correction moves 0 pointers; the run still leaves 8 run records, one of them failed. |
| DD-LN-13 | How is a value treated that is carried into a row from before it? | Named per table as carried columns (score at the start, ordinals, the parent of a chance, the side). Their inputs are the earlier rows of the game: resolved to the partition, never stored. | A fold is stateful. The honest answer for a score at the start is "everything before"; the useful answer for the row is its own range. |
| DD-LN-14 | May a stage run from code files that are in no commit? | During the freeze yes: the run record says how many declared files are not at the commit. The production runner refuses. | Measured: 1,542 of 1,542 run records of the prototype come from uncommitted files. Their lineage resolves to hashes, not to recoverable code. Open question OQ-DP-LN-5. |

<details><summary><b>Options not taken (19), each with the reason</b></summary>

| Decision | Option | Why not |
|---|---|---|
| DD-LN-1 | A lineage string or list of input ids on every row. | R-DQ-04 forbids it on frame tables (about 1.6 million rows per game); on aggregate rows it stores hundreds of ids where a filter and two hashes say the same. |
| DD-LN-1 | Only the partition manifest. | R-EN-19 asks for the inputs of a row; "the whole game" does not explain one number. |
| DD-LN-1 | A separate table of (output row, input row) edges for every table. | Measured: 719,639 edges for 143,681 rows, 29 % of the partition bytes, on top of the key columns the tables need anyway. It is also only as good as the code that fills it; the classes are checked against a brute-force list (ALG-LN-7). |
| DD-LN-2 | A run_id (and created time) column on every row. | Two runs on the same inputs would write different bytes: no skip by key, no byte-identical rebuild (R-EN-16). |
| DD-LN-3 | The output keys of the whole upstream partitions (R-EN-09 as written). | Any upstream change re-runs everything below it, even when the content this stage reads is the same. Measured: with the team-foul count of the bonus changed, the fold gives new content in 37 games and the three stages below it are skipped in all 37. |
| DD-LN-3 | File modification times. | Not content: a copy or a restore changes them. |
| DD-LN-4 | The bytes of the config files (the K09 harness today). | A comment or a journal entry rebuilds every game. |
| DD-LN-4 | The whole parsed file. | A param of another item in the same file rebuilds stages that never read it. |
| DD-LN-5 | The git commit of the repo. | Every commit, of a document or of another stage, would re-key every output; a dirty tree has no commit. Measured: all 1,542 run records of the prototype come from files that are in no commit. |
| DD-LN-6 | An OpenLineage or data-versioning server. | A service to run for one machine; the standard defines no row-level lineage, which is what the owner asked for. |
| DD-LN-7 | The rows in [from, to), as this pack first said. | The closing row is an input: it gives the end clock, and the points it carries belong to what was open before it. Measured against the brute-force list: 5,059 of 5,062 possessions, 6,319 of 6,319 chances and 1,867 of 1,941 lineup stints have another input set than [from, to) gives. |
| DD-LN-8 | One input set per row. | A team row holds an extreme (largest lead) and a length (game seconds) that every event of the game feeds; per row the set is the whole game for every row. |
| DD-LN-9 | In the partitions the manifest's input list names. | A partition is content: a run of another version that reaches the same key finds it and writes nothing, so the manifest names the inputs of the first run only. Measured: 78 partitions are bound by the snapshot before and after a correction; 363 of 363 rows checked in them resolve to another pull in each. |
| DD-LN-10 | Everything reachable from the file through any input edge. | Through a shared partition this reaches the outputs of the other version of the game. Measured: 13 to 15 partitions reachable from a pull, 10 to 12 flagged by the rule, which is exactly what the pointer log says that pull's snapshots bind and no other does. |
| DD-LN-10 | Every partition whose manifest input list reaches the file, as this pack first said. | Misses the partitions the new version shares with the old one from the side of the new pull, and holds the old ones for both. |
| DD-LN-11 | Compute every slice hash again from the data (ALG-LN-1 as first written). | Correct, and kept as the fall-back, but it reads and hashes every input. Measured: 8.8 to 11.1 % of the first run at this tier over four runs, over the 5 % of R-EN-09; planned: 1.3 to 1.4 %. |
| DD-LN-12 | Each stage moves its pointer when it ends (the runner of item 4). | A failure in the fold leaves the new events current above the old state: a snapshot of two versions. |
| DD-LN-13 | Listed like the row's own inputs. | Measured: 375,783 carried inputs for 5,062 possessions (74 a row) against 11,906 inputs of their own (2.4 a row). |
| DD-LN-14 | Always: the file hashes are in the version document. | A hash names the bytes but cannot bring them back; only a commit can. |

</details>

### 6.3 Schemas

| Table | Change | Grain and key | Columns (all of a new table; those this item names of an existing one) | Why, or note |
|---|---|---|---|---|
| `stage_runs` | new | one row per execution of one stage for one partition (the run record per stage; one JSON file per run)<br>key: `run_id` | `run_id`, `stage`, `dag_node`, `game_id`, `status`, `planned`, `started_utc`, `finished_utc`, `duration_s`, `cpu_s`, `gpu_s`, `api_calls`, `cost_usd`, `code_version`, `git_commit`, `n_code_files_not_at_commit`, `config_hash`, `output_key`, `inputs`, `outputs`, `counts`, `error` | The run record per stage execution that R-EN-19 asks for: inputs with their hashes, code version, config hash, row counts, duration, cost and status. run_records stays the record of a whole runner run. |
| `stage_outputs` | new | one row per output partition of a stage (the partition manifest; R-EN-09)<br>key: `table_name`, `output_key` | `table_name`, `output_key`, `stage`, `game_id`, `pass`, `code_version`, `config_hash`, `inputs`, `n_rows`, `bytes`, `content_hash`, `file_sha256`, `schema_version`, `first_run_id`, `created_utc` | The manifest of one output partition: its key, what it was made from, its row count and its file hash. It is the edge that lineage walks and the proof that a file is what its key says. |
| `snapshots` | new | one row per snapshot id that a logged value or a stat correction names (append-only)<br>key: `snapshot_id` | `snapshot_id`, `as_of_known_utc`, `logged_utc`, `bound`, `n_partitions` | A snapshot id is a hash. This table keeps the list of partitions the id stands for, so a lineage handle can still be opened after a pointer has moved. |
| `version_documents` | new | one row per code version and per config hash that a run record names (one JSON document each; written once)<br>key: `version_id` | `version_id`, `kind`, `parts`, `first_run_id` | The parts behind a code version or a config hash: the files and the parsed values. A hash alone does not say what changed; the document does. |
| `current_pointers` | new | one row per move of the current pointer of one (table, game, pass); append-only<br>key: `table_name`, `game_id`, `pass`, `set_at_utc` | `table_name`, `game_id`, `pass`, `output_key`, `supersedes_output_key`, `set_at_utc`, `known_from_utc`, `reason`, `set_by_run_id` | Which output is current per table, game and pass, as an append-only log with the time it became known. Nothing is overwritten; an as-of session and a pin are read from it. |
| `raw_pulls` | changed | as `schema/tables` | `pull_id`, `request_key`, `etag`, `sha256_received`, `sha256`, `body_path`, `fetched_at_utc`, `headers` |  |
| `events` | changed | as `schema/tables` | `event_id`, `source_play_id`, `occurrence`, `source_order_index`, `order_index`, `order_source`, `side` |  |
| `state_transitions` | changed | as `schema/tables` | `transition_id`, `source_event_id`, `order_index` | one event column (source_event_id); supersedes_id is not written by a re-pull correction; state_version and known_at_utc are view columns (column_redefinitions of the change set) |
| `state_segments` | changed | as `schema/tables` | `segment_id`, `opened_by_transition_id` |  |
| `possessions` | changed | as `schema/tables` | `possession_id`, `possession_key`, `start_transition_id`, `end_transition_id` |  |
| `chances` | changed | as `schema/tables` | `chance_id`, `chance_key`, `possession_key`, `start_transition_id`, `end_transition_id` |  |
| `lineup_stints` | changed | as `schema/tables` | `stint_num`, `stint_key`, `start_transition_id`, `end_transition_id` |  |
| `run_records` | kept | as `schema/tables` | `run_id`, `git_commit`, `config_hashes`, `input_hashes` | one row per runner run; stage_runs is the per-stage record R-EN-19 asks for |

| View | Layer | Grain | Reads | Columns this item names | Why |
|---|---|---|---|---|---|
| `v_lineage` | catalogue | one row per (table, output partition) | `stage_outputs`, `stage_runs`, `current_pointers` | `table_name`, `output_key`, `stage`, `game_id`, `pass`, `code_version`, `config_hash`, `first_run_id`, `n_rows`, `content_hash`, `file_sha256`, `is_current`, `known_from_utc` | One row per output partition with its stage, versions, first run and whether it is current. The first stop of a lineage walk and of the inspector of a selected value. |

Types, null rules and the definition of every column: `schema/platform_changes.yaml` (proposed, not applied).

The column lists are those of schema/platform_changes.yaml. The integration of 20 Nov applied what the prototype showed (proposals PP-LN-1 to PP-LN-4): table snapshots, table version_documents, more fields on a run record, the source of every input in a manifest, and four columns dropped because the rows resolve without them.

**Lineage classes** (how a row of a table names its inputs):

| Class | Rule |
|---|---|
| `file` | The row is a registered raw file. Inputs: the bytes (the sha256 of the body), the request and every response header. |
| `key` | The row carries the id of its input row(s) in a column, or its partition names the address. A play row: its position in the pull the manifest names, checked by its row hash. A row of the game list or of the official box: the address in the manifest; the row is made again from the file. An event: the source's play id and its occurrence. A transition: the event that triggered it (state_transitions.source_event_id); with none, the game row. A segment: the transition that opened it (state_segments.opened_by_transition_id) and the one that closed it. A diff, change-set or stat-correction row: the row of the same identity in the older and in the newer snapshot. |
| `range` | The row carries a from key and a to key. Its inputs are the rows of the stage's declared slice from the one to the other, both included (DD-LN-7): possessions and chances over the transitions that move the ball or the score; lineup stints over the lineup segments of their side. |
| `rule` | The row carries only its grain keys. Its inputs are the rows the stage's declared rule selects for those keys, per output column (DD-LN-8). Box rows and metric values. A count of 0 has no input row and resolves to the partition it was counted over; an extreme or a length resolves to every row of that partition. |
| `partition` | No row-level inputs. The row resolves to its partition's manifest and through it to the input partitions (frame and second tables, gate results, catalogue rows). |
| `carried` | Not a class of a table but of a column (DD-LN-13). In possessions: the number, the two scores at the start, the side. In chances: the number, the possession it belongs to, the side. In lineup stints: the number. A carried column resolves to the earlier rows of the game. Through it an earlier row can also decide whether the row exists: a possession opens only while a side holds the ball. |

**The stage graph.** The graph of the prototype pipeline, as the code declares it (lineage.graph_checks compares the two; a config entry is "file: dotted keys", or the file alone for the whole file). Catalogue tables (stage_runs, stage_outputs, current_pointers, pbp_versions, pbp_version_pulls) are written by the runner around every stage, not by a stage. Every stage names fold_all.py (the pass name of every partition path is defined there) and pbp_versions.py (the one partition writer); in production each stage has its own module and names that. The stages in run order are the table of [section 2.1](#21-the-path-of-a-row); what each declares:

<details><summary><b>Declared config keys and code files of the 14 stages</b></summary>

| Stage | Config it declares | Code it declares |
|---|---|---|
| `raw_register` | none | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/lineage.py`, `tools/specgen/platform/pbp_versions.py` |
| `pbp_parse` | config/data_platform.yaml: pbp_versions.params.field_classes.value | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py` |
| `pbp_diff` | config/data_platform.yaml: pbp_versions.params.field_classes.value, pbp_versions.params.rekey_clock_tol_s.value | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py` |
| `events_from_pbp` | config/state_machine.yaml: pbp_mapping | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/state/k09_fold.py` |
| `state_fold` | config/state_machine.yaml; config/invariants.yaml: constants | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/state/k09_fold.py` |
| `games_ingest` | none | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/specgen/platform/query_layer.py` |
| `team_box_ingest` | none | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/specgen/platform/query_layer.py` |
| `player_box_ingest` | none | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/specgen/platform/query_layer.py` |
| `game_gate` | config/state_machine.yaml; config/invariants.yaml: constants; config/data_platform.yaml: team_neutral.break_classes, team_neutral.params | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/specgen/platform/query_layer.py`, `tools/state/k09_fold.py` |
| `possessions_chances` | none | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py` |
| `lineup_stints` | config/invariants.yaml: constants.half_length_s, constants.extra_period_length_s | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/state/k09_fold.py` |
| `box_from_pbp` | config/invariants.yaml: constants.half_length_s, constants.extra_period_length_s | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py`, `tools/specgen/platform/query_layer.py`, `tools/state/k09_fold.py` |
| `change_sets` | config/data_platform.yaml: pbp_versions.params.ordinal_dimensions.value | `tools/specgen/platform/dplib.py`, `tools/specgen/platform/fold_all.py`, `tools/specgen/platform/pbp_versions.py` |
| `metric_serving` | config/metrics.yaml: the formula text of each bound metric | `tools/specgen/platform/query_layer.py` |

</details>

### 6.4 Algorithms

Exact, numbered steps. Open one to read it.

<details><summary><b>ALG-LN-1. Running one stage for one game (9 steps)</b></summary>

1. Resolve the inputs: for each declared read take the bound partition of the game and compute the slice hash over the declared columns (and dimensions), rows sorted by the table's primary key. A raw file's key is the sha256 of its body. Every input names the partition or raw file it was read from, the game row included.
2. Before step 1, try the plan: the stage is up to date when a run record of the stage with today's code version and config hash names, as its inputs, exactly the partitions that are current now. Then its output key is the one that run gave, no data is read, and the stage logs skipped_cached. Else go on with step 1.
3. config_hash = cf- id of the parsed values of the declared config keys. code_version = cv- id of the declared code files and the lockfile. Each is stored once as a document under its id.
4. output_key = ok- id of (stage id, code_version, config_hash, sorted [input name, slice hash]).
5. If a manifest for (table, output_key) exists for every table the stage writes: write a run record with status skipped_cached and stop.
6. Else run the stage. Sort each output by its primary key; assert unique keys; write the Parquet file to a temp name and rename.
7. Write the manifest: the stage_outputs row with the row count, bytes, content_hash, file_sha256, the input list (name, slice hash, source partition or raw file with its address) and first_run_id.
8. Write the run record (status ok, or failed with the error). Note the pointer move when the new key differs from the current one (reason first_build, pbp_correction, config_change or code_change; known_from_utc = the largest known_at_utc of the pulls the output descends from).
9. When the last stage of the game's run has succeeded, append every noted pointer line with one time. When a stage failed, append none.

</details>

<details><summary><b>ALG-LN-2. Resolving the lineage of one row inside a snapshot (8 steps)</b></summary>

1. A snapshot is one output key per (table, game, pass). Take the row's partition from it.
2. Hop 1, row to partition: read the manifest; compute the sha256 of the file again and compare with file_sha256. A partition that fails here is never opened.
3. Hop 2, partition to run and versions: the run record of first_run_id exists, is ok and holds the manifest's code version and config hash; both open to documents that give the id again; and some run record of the stage (ok or skipped_cached) names, as its inputs, the partitions this snapshot binds.
4. Hop 3, row to input rows by the lineage class of the table: key - read the rows the key columns name; range - the rows of the declared slice from the from key to the to key, both included; rule - the rows the stage's rule selects for the row's grain keys and the column asked; partition - every row of the input partitions; file - the raw file.
5. Repeat steps 2 to 4 on each input row until a raw row is reached: a play row at (pull, position in the file), a game or box row at (pull, address).
6. Last hop, to the bytes: the sha256 of the stored body equals the pull row's sha256; the raw row at the address is the stored row (a play row by its row hash; a game or box row made again from the file).
7. Resolved = every hop returned at least one row (or a declared empty case: a count of 0, a transition the fold infers), every hash computed again is equal. A miss names the hop and the table.
8. Report the hops in the one unit of rule X-18: table-to-table steps of the longest chain from the row down to the raw pull row, the last step to the pull included, and name the row the count starts from.

</details>

<details><summary><b>ALG-LN-3. The 1 % test (6 steps)</b></summary>

1. For every table the stage graph writes: list (game, row id) of every row of the current snapshot, sorted. For the three tables of a correction: every row of every partition. For served values: every logged answer behind which rows were aggregated.
2. Draw max(lineage_sample_min_rows, ceil(lineage_sample_share x rows)) rows without replacement with a generator seeded by lineage_sample_seed and the table name (all rows when the table is smaller).
3. Resolve each by ALG-LN-2 (a served value by ALG-LN-5 steps 1 to 5). Count resolved, and for each miss the hop that failed.
4. Cross-check: for the sampled rows of class range and rule, the input rows equal the brute-force list of ALG-LN-7.
5. Old versions: the same draw from the snapshots before each correction. Each row resolves and does not reach the pull of the correction; no current row reaches the old pull.
6. Report per table: rows, sampled, resolved, largest hop count, cross-check. Pass when resolved = sampled on every table.

</details>

<details><summary><b>ALG-LN-4. The tamper test (6 steps)</b></summary>

1. Copy the lake. With a seeded generator choose a file and one bit of it: a stored raw file, the body of a raw file as received (the stored file is written again around it), or a partition file.
2. Verify: compute again the sha256 of every body a pull row names and of every file a manifest names. Expect exactly one mismatch: the chosen file.
3. Flag: start with the changed file. A partition is flagged when every run that gave it (its manifest, and every run record with that output, skipped runs included) read a flagged input. Repeat until nothing is added.
4. Expect, for a raw file, from the pointer log alone: the partitions the snapshots of that pull bind and no snapshot of another pull of the game binds, and the diff and change sets of the correction. Expect nothing of another game.
5. Flag the logged values: those whose snapshot binds a flagged partition and that are a value of that game, or a season value of one of its two teams.
6. When the changed body still reads as JSON: register it as a new pull on a copy. It is a new pull and a new version; no file of an older output changes (this is item 4).

</details>

<details><summary><b>ALG-LN-5. Why is this number what it is (7 steps)</b></summary>

1. Input: a lineage_handle. Read its logged request. Open the snapshot it names from the snapshot log.
2. Find the binding: the variant of the metric whose compiled text has the logged binding_hash. Ask the entry point again; the answer with the same handle is the value.
3. Show the binding: registry name, formula text, compiled SQL, binding_hash, parameters.
4. Run the binding's inner query without the aggregation: the grain rows that were aggregated, each with its component values. Added up again they give the components of the answer.
5. For each grain row and each component: the stored rows behind the columns the component names (the column lineage of the view: an official box row, or a fold row of that column; the other team's row for an opp\_ column). Apart from them: the rows the grain row is conditioned on (the game row, the gate row).
6. Resolve each stored row by ALG-LN-2, per column. Show the snapshot: for every table read, the output key, code version, config hash and known_from_utc.
7. Output a tree: value, components, grain rows, stored rows, events, raw row addresses. A public copy holds counts; text only of a made-up game.

</details>

<details><summary><b>ALG-LN-6. Measuring the storage cost of lineage (3 steps)</b></summary>

1. Per table of the current snapshot: compressed bytes of each lineage key column from the Parquet footer; bytes of the manifest; bytes of the run records that wrote the partitions.
2. Per table: (key-column bytes + manifest bytes + run-record bytes) / rows = bytes per row; the same sum / partition bytes = share. Reported with and without the run records, and apart for the columns that exist only for lineage.
3. The rejected edge table of DD-LN-1 is built once from the input rows of every row, written as Parquet, measured and deleted.

</details>

<details><summary><b>ALG-LN-7. The brute-force list of a row's inputs (6 steps)</b></summary>

1. For one game and one stage of class range or rule: run the stage on its stored inputs. The output must equal the stored partition.
2. Delete one input row and run the stage again. A score is stored as a running total, so the step the deleted row made is taken out of the totals after it; else a deleted basket shows as a change of the next one.
3. For each output row note what happened: gone, a column of its own differs, or only carried columns differ.
4. Do this for every input row. The input rows that changed an output row are its inputs by brute force.
5. Compare. Inside the row's range the brute-force inputs equal the rows the rule names. Before the range an input may change carried columns, or take the row away through the state carried in; it never changes a column of the row's own. After the range there is none. For a box row the comparison is per column; a count of 0 has no input.
6. A row the stage does not read (a segment of another dimension) changes nothing.

</details>

<details><summary><b>ALG-LN-8. Checking what a stage declares (6 steps)</b></summary>

1. Pack against code: the stage graph of the pack equals the stage table the runner is handed, in writes, config keys and code files. Every input table a run record names is a declared read.
2. Code reach: from the functions of a stage follow the names they use: globals, attributes taken from repo modules, the methods of classes, and the module-level values those names are assigned from. Every repo file reached is declared. The partition writer counts for every stage.
3. Config reads: wrap the config mappings the stages read through by a recorder; run each stage on one game; every key read is declared.
4. Selective re-run: copy the declared code and config to a private folder, make one change, and run every stage of every game with the versions and the config of that folder. Five changes: a comment and an undeclared key; a config value of the fold; a config value of the gate; a comment in a code file of item 2; a comment in the harness.
5. Expect: every stage that declares the change runs; a stage below runs only when an input slice changed; nothing else runs.
6. Build a lake from nothing under the same change. Its current partitions equal those of the lake that was run again, file for file.

</details>

### 6.5 Parameters

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `lineage_sample_share` | 0.01 | share of rows | The share R-EN-19 names. | requirement: R-EN-19 (a random 1 % of output rows) |
| `lineage_sample_min_rows` | 30 | rows per table | 1 % of a small table (74 team-game rows) is less than one row; thirty rows per table make a miss rate of 10 % visible with probability 0.96. | definition: 1 - 0.9^30 = 0.958 |
| `lineage_sample_seed` | 20261111 | seed | A fixed seed makes the sample repeatable. | definition: the date of this pack |
| `lineage_max_hops` | 5 | hops | The bound R-DQ-04 gives for the manifest chain from a row to raw pulls. This pack first said the longest chain here has 4 hops; that was wrong. The stage graph is 7 stages deep. | requirement: R-DQ-04 (resolves in at most 5 hops); measured: results/platform_test/lineage.json#hops - manifest chain 5 for the box tables, 6 for change sets and stat corrections; row chain up to 8 |
| `lineage_overhead_cap_share` | 0.2 | share of partition bytes | A planning cap, written before the measurement. Kept as written so that the miss stays visible (ACC-DP-LN-9, OQ-DP-LN-4). | assumed: not derived from a measurement; measured since: results/platform_test/lineage.json#overhead - 22.4 % without run records, 28.8 % with them, 17 bytes per row |
| `skip_time_share` | 0.05 | share of the first run's wall time | The bound R-EN-09 gives a second run over built outputs. | requirement: R-EN-09 (second run under 5 % of the first); measured: results/platform_test/lineage.json#rebuild - 0 files written; the times are volatile and kept out of the compared result (1.1 % planned, 6.5 % with every slice hashed again in the run of 2 Dec that the results file holds; 1.3 % and 11.1 % on 20 Nov) |
| `tamper_trials` | 5 | trials of each kind | Five files and bits for each of the three kinds of change; each must give exactly one mismatch. | assumed: enough to show the rule on different games; cheap to raise |
| `run_time_tolerance_share` | 0.1 | share of wall time | The tolerance N-RR-11 names for the sum of the run durations against the wall time of the pipeline: a larger hole is a step without a record. | assumed: a tenth, as the row was first written; measured: results/platform_test/lineage.json#run_records - 89 to 93 % of the first build sits inside run records over five runs |

### 6.6 What the prototype measured

| Check | Result |
|---|---|
| The 1 % test (R-EN-19) | 1,841 of 1,841 sampled rows resolve to input files, input rows, config hash and code version, on 18 of 18 tables (160,378 rows in all); 714 partition files and 71 raw files hashed again on the way |
| Old lineage after a correction | 1,526 of 1,526 rows of the snapshots before a correction resolve, 0 reach the new pull; 78 partitions are shared by both snapshots and 363 of 363 rows checked in them resolve to a different pull in each |
| Brute-force cross-check | every input row of every game deleted once: 0 of 14,185 rows have inputs that differ from the rule; 0 inputs after a row. Read half-open, as first written, 6,319 of 6,319 `chances`, 1,867 of 1,941 `lineup_stints`, 5,059 of 5,062 `possessions` rows would name the wrong inputs |
| Stage graph | 14 stages, 18 tables written: 0 cycles, 0 tables with two writers, 0 reads without a writer; 0 stages differ from the code; 0 reach a file they do not declare. Longest chain: 7 stages |
| Run records | 1,542 stage executions (722 ok, 820 skipped_cached), 0 with a missing field (the 22 field names of the change set, 5 of an input, 6 of an output); 13 of 13 version ids open to their parts; run records hold 91 % of the wall time of the first build |
| A forced failure | stage `state_fold` made to raise: 1 failed record with its error and inputs, 0 pointers moved, the raw pull kept. The same bytes registered again run 0 stages (a failed correction stays stuck; proposal PP-LN-5) |
| Rebuild | 880 of 880 partitions equal in two builds, 0 duplicate row ids; a second run writes 0 files and takes 1.1 % of the first when planned from the run records (6.5 % as first written, hashing every slice again) |
| Tamper | 15 trials (one byte changed): 5 on `stored_raw_file`; 5 on `received_body`; 5 on `partition_file`. In 15 exactly one hash mismatch, the changed file; 0 partitions of another game flagged; 0 mismatches after the files are put back |
| Trace of a number | 3 of 3 traces on a held game reach exactly the raw play rows a direct count from the file gives |
| Storage cost | **17 bytes per row, 28.8 % of the partition bytes** (cap 20 %); 22.4 % without run records. An edge table, the rejected option, would add 29 % (719,639 edges) |
| Hops | one unit (rule X-18): table-to-table steps from the row down to the raw pull row. Bound 5 (R-DQ-04). **Manifest chain at most 6** (over the bound: change_sets, stat_corrections); **row chain at most 8** (over the bound: change_sets, metric_value_log, player_game_pbp, stat_corrections) |

Per table:

| Table | Lineage class | Rows | Sampled rows that resolve | Manifest chain (hops) | Row chain (hops) | Lineage bytes per row, without run records |
|---|---|---:|---:|---:|---:|---:|
| `chances` | range | 6,319 | 64 of 64 | 4 | 4 | 35.8 |
| `change_sets` | key | 7,417 | 75 of 75 | 6 | 6 | - |
| `events` | key | 17,807 | 179 of 179 | 2 | 2 | 6.2 |
| `game_gate_results` | partition | 37 | 30 of 30 | 4 | 4 | 1336.8 |
| `games` | key | 37 | 30 of 30 | 1 | 1 | 805.7 |
| `lineup_stints` | range | 1,941 | 30 of 30 | 4 | 5 | 40.3 |
| `metric_value_log` | rule | 5,588 | 56 of 56 | - | 7 | - |
| `pbp_diffs` | key | 3,128 | 32 of 32 | 2 | 2 | - |
| `pbp_plays` | key | 17,807 | 179 of 179 | 1 | 1 | 40.5 |
| `player_box` | key | 396 | 30 of 30 | 1 | 1 | 72.2 |
| `player_game_pbp` | rule | 789 | 30 of 30 | 5 | 6 | 67.3 |
| `possessions` | range | 5,062 | 51 of 51 | 4 | 4 | 29.0 |
| `raw_pulls` | file | 78 | 30 of 30 | - | 0 | - |
| `stat_corrections` | key | 486 | 30 of 30 | 6 | 8 | - |
| `state_segments` | key | 74,121 | 742 of 742 | 3 | 4 | 4.0 |
| `state_transitions` | key | 19,221 | 193 of 193 | 3 | 3 | 5.2 |
| `team_box` | key | 70 | 30 of 30 | 1 | 1 | 405.9 |
| `team_game_pbp` | rule | 74 | 30 of 30 | 5 | 5 | 716.5 |

Selective re-run (one change at a time, then every current partition compared with a build from nothing):

| Change | Stage executions | Run | Skipped with a changed input | Run without a reason | Partitions equal to a clean build |
|---|---:|---:|---:|---:|---|
| one declared code file changed without effect (a comment at the end of query_layer.py) | 329 | 181 | 0 | 0 | 477 of 477 |
| one declared code file changed without effect (a comment at the end of the K09 harness) | 329 | 185 | 0 | 0 | 477 of 477 |
| a comment added to the two harness configs and a key no stage declares changed (invariants: status) | 329 | 0 | 0 | 0 | 477 of 477 |
| one declared config value with an effect: the team-foul count of the bonus, one lower | 329 | 74 | 0 | 0 | 477 of 477 |
| one declared config value with an effect: the break cap of the game gate, a tenth of its value | 329 | 37 | 0 | 0 | 477 of 477 |

### 6.7 Acceptance

| Acceptance row | Metric | Scope | Threshold | Status | Measured, or why not | Results | On fail |
|---|---|---|---|---|---|---|---|
| ACC-DP-LN-1 | sampled rows that resolve to input files (hash computed again), input rows, config hash and code version; rows of a snapshot before a correction that still resolve; rows that reach the pull of the other version | every table of the stage graph, sample of ALG-LN-3 | 100 % on every table; 100 %; 0 | met | 1,841 of 1,841 sampled rows resolve on 18 of 18 tables (160,378 rows); 714 partitions and 71 raw files hashed again on the way; 1,526 of 1,526 rows of the snapshots before a correction resolve, 0 reach the new pull; of 1,528 current rows of those games 0 reach the old pull | `results/platform_test/lineage.json#sample_test` | lineage defect - name the hop |
| ACC-DP-LN-2 | sampled rows of class range and rule whose input rows differ from the brute-force list; the same over every row; inputs after a row; earlier inputs that change a column of the row's own | the five range and rule tables of every held game (ALG-LN-7) | 0; 0; 0; 0 | met | 0 of 205 sampled rows differ; 0 of 14,185 rows of 37 games; 0 inputs after a row; 0 earlier inputs that change a column of the row's own. Read half-open, as first written, 13,245 of 13,322 range rows differ | `results/platform_test/lineage.json#cross_check` | a lineage rule is wrong |
| ACC-DP-LN-3 | cycles in the stage graph; tables with two writers; reads without a writer or source; stages whose declaration in the pack differs from the code; stages that reach an undeclared code file; stages that read an undeclared config key | lineage.stage_graph, the stage table of the code, one game for the config recorder | 0 each | met | 14 stages, 18 tables written: 0, 0, 0, 0, 0 and 0. Before the declarations were completed: 10 of 13 stages reached an undeclared file and 1 read undeclared config keys | `results/platform_test/lineage.json#graph` | graph or declaration defect |
| ACC-DP-LN-4 | stages that declare a change and did not run; stages that ran without a declared change or a changed input; current partitions equal to a build from nothing | five changes of ALG-LN-8 on the prototype lake, 329 stage executions each | 0; 0; all | met | comment and undeclared key: 0 of 329 run. Config value of the fold: 74 (fold and gate, 37 games). Config value of the gate: 37. Code file of item 2: 181. Harness file: 185. 0 declaring stages not run, 0 run without a reason, 477 of 477 current partitions equal to a build from nothing in all five | `results/platform_test/lineage.json#selective_rerun` | an undeclared dependency |
| ACC-DP-LN-5 | stage executions with a complete run record; version ids that open to their parts; a forced failure leaves a failed record and moves no pointer; share of the wall time inside run records | the prototype run | 100 %; 100 %; yes and 0; within run_time_tolerance_share of 1 | met | 1,542 stage executions (722 ok, 820 skipped_cached), 0 with a missing field; 13 of 13 version ids open to their parts; the forced failure left 1 failed record among 8 and moved 0 pointers; 91 % of the wall time of the first build sits inside run records (89 % before the parse was timed whole and the lake was no longer walked on every pull). A missing field is counted against the names of the change set: 22 fields of a record, 5 of an input, 6 of an output (until 0.1.1 against the names the prototype used, three of which were not those of the spec) | `results/platform_test/lineage.json#run_records` | runner defect |
| ACC-DP-LN-6 | content partitions with equal file hash in two builds; duplicate keys; files written and time share of a second run | the prototype lake | 100 %; 0; 0 files and &lt;= skip_time_share | met | 880 of 880 partitions equal in two builds; 0 duplicate ids; a second run skips 329 of 329 stages and writes 0 files. Time: 1.1 % of the first run when planned from the run records, 6.5 % when every slice is hashed again (wall times of one run; they move from run to run and are not compared by --check) | `results/platform_test/lineage.json#rebuild` | something run-dependent is inside a content partition (rule X-1) |
| ACC-DP-LN-7 | hash mismatches found; partitions flagged of another game; raw-file trials whose flagged set equals the expected set | tamper_trials trials of each of the three kinds of ALG-LN-4 | exactly 1 per trial, the changed file; 0; all | met | 15 trials over 958 files each: 15 with exactly one mismatch, the changed file; 0 partitions of another game; 10 of 10 raw-file trials flag exactly the expected partitions (10 to 12 partitions with 3,301 to 5,354 rows, where 13 to 15 are reachable). 2 of 5 changed bodies still read as JSON and became a new pull and a new version with 0 older files changed | `results/platform_test/lineage.json#tamper` | verify or flagging defect |
| ACC-DP-LN-8 | traces that reach raw play rows, with the rows reached per component equal to the rows a count on the raw file gives | three metric values on one held game, served from the fold alone | 3 of 3 | met | 3 of 3 on game P01: 52 field-goal tries; 24 makes, 9 threes and 52 tries behind the effective field-goal percentage; 8 makes of one player. 4 hops from the value to the raw pull for these three, which read count columns of the box (value, box row, event, play row, pull; rule X-18). The largest count over the sampled served values is 7 (a value that reads minutes: ACC-DP-LN-10). A fourth value, served from the official box, ends at the number in the box file in 2 hops | `results/platform_test/lineage.json#trace` | trace defect |
| ACC-DP-LN-9 | lineage bytes per row and as a share of partition bytes | the partitions of the current snapshot of the prototype lake | reported; total &lt;= lineage_overhead_cap_share (a Should row) | **failed** | 17 bytes per row; 28.8 % of the partition bytes (key columns 16.6 %, manifests 5.8 %, run records 6.4 %); 22.4 % without run records<br>The cap of 20 % is missed. A play-by-play-tier row is about 60 bytes on disk and a key is a 16-character hash that does not compress, so a share is a hard measure here: the same 17 bytes would be under 1 % of a frame row. The largest single column is the 64-character row hash of the play rows (7.4 % of all partition bytes). Storing it at 16 characters would bring the total to about 23 %. Not hidden and not re-scoped: OQ-DP-LN-4. | `results/platform_test/lineage.json#overhead` | reported; drop a key column that a rule can replace |
| ACC-DP-LN-10 | largest hop count of the manifest chain and of the row chain down to the raw pull (hops in the unit of rule X-18) | every partition of the prototype lake; the sample of ALG-LN-3 | &lt;= lineage_max_hops | **failed** | manifest chain: at most 5 for the 13 tables of a snapshot (5 for the two box tables), 6 for change sets and stat corrections. Row chain: 6 for a player box row, 7 for a served value, 8 for a stat correction<br>R-DQ-04 says 5. The stage graph is 7 stages deep (raw file, play rows, events, fold, lineup stints, box rows, change sets), so a table written about the box tables is 6 manifest hops from a pull, and a row chain is longer again because a segment reaches its event through its transition. The bound holds for every table a snapshot binds. It cannot hold for the rest without dropping a stage. OQ-DP-LN-3. | `results/platform_test/lineage.json#hops` | the bound does not fit the graph - decide the bound |

### 6.8 The prototype

- **Tool:** `tools/specgen/platform/lineage.py`. **Results:** `results/platform_test/lineage.json`. Status: run.
- **Run again:** `python tools/specgen/platform/lineage.py --check` runs the prototype on the private data and compares with the results file (times left out).
- **Pipeline:** The pipeline of items 1, 2 and 4, unchanged inside: raw file -> play rows -> events -> fold -> gate -> possessions and chances -> lineup stints -> box rows -> served value, and one synthetic correction per game as a second pull. Around it: the source files of the game row and of the official box are stored like a pull; every input names its partition; the pointers of a game move together; every run record is completed.
- **Private outputs:** Under the private scratch of label ev-lineage: the lake (880 partitions, 78 raw files, 1,542 run records, 13 version documents, the snapshot log; 33 MB), the traces with ids, the list of cross-check misses (empty), the run logs.

What the prototype proved:

- R-EN-19: 1,841 of 1,841 sampled rows of 18 tables resolve to raw rows and to bytes that hash again (160,378 rows in all).
- A correction keeps old lineage readable: 1,526 of 1,526 rows of the snapshots before 37 corrections resolve to the old pull or the game row, none to the new pull.
- Lineage is read inside a snapshot: 78 partitions are shared by the snapshot before and after a correction; 363 of 363 rows checked in them resolve to a different pull in each.
- The range and rule classes against a brute-force list (every input row of every game deleted once): 0 of 14,185 rows differ. The range is closed; read half-open 13,245 of 13,322 range rows differ.
- Carried state measured: 5,025 of 5,062 possessions hold a value carried in from before (74 earlier inputs a row); 112 possessions take their side from an earlier transition, and 13 rows exist only through the state carried in.
- The stage graph equals the code. A walk of the code found an undeclared file in 10 of 13 stages and a recorder one stage reading undeclared config; all are declared now (0 and 0).
- Selective re-run: five changes, 0 stages missed, 0 run without a reason, and the lake equals a build from nothing each time (477 of 477 partitions).
- Run records: 1,542 stage executions, 0 incomplete; 13 of 13 version ids open to their files and values; a forced failure leaves a failed record and moves no pointer.
- Rebuild: 880 of 880 partitions byte-equal in two builds. A second run writes nothing; planned from the run records it reads no partition.
- Tamper: 15 of 15 trials find exactly the changed file; the flagged partitions are those of that pull and of no other game.
- Trace: three values of one game reach exactly the raw play rows a direct count gives; one value from the official box ends at its number in the box file.
- Cost: 17 bytes of lineage per row. As a share of this small tier that is 28.8 %, over the planned 20 % (failed, a Should row).

What it does not prove:

- Nothing about frame or second tables (class partition): none is built.
- The hop bound of R-DQ-04 holds for the tables of a snapshot only (ACC-DP-LN-10, failed).
- The brute-force list covers the range and rule stages. The fold itself (class key) is not checked this way: one fold takes 0.1 s and a game has about 480 input rows.
- The code walk follows names; a file read through a path built at run time would escape it.

Changes it needed in the other prototypes:

- query_layer.py: run_ingest takes the raw file its manifest names. Stage declarations completed: the three ingest stages name pbp_versions.py and fold_all.py, the box stage names the harness, the gate declares the fold's config.
- pbp_versions.py: a run record holds its start and its end; the record of the parse starts before the parse; the diff and the change sets write their own run record; the manifest of a change set names the older output too. Stage declarations completed: every stage names fold_all.py, the lineup and box stages name the harness.
- After these changes the output keys of items 2 and 4 are new; their results hold no key. Both --check runs and all tests of tests/platform were run again (see the report of this item).

### 6.9 Proposals this item wrote against other files

| Proposal | Against | Change | Why, or the fault | Evidence | What the integration did with it |
|---|---|---|---|---|---|
| PP-LN-1 | schema/platform_changes.yaml, new catalogue table for snapshots | One row per snapshot id: the id, the record-time cut, when it was logged, the list of (table, game, pass, output key) it stands for. Written when a session that logs a value is opened. | A snapshot id is a hash. Without the list a lineage handle cannot be opened once a pointer has moved. | measured: results/platform_test/lineage.json#sample_test - 56 of 56 sampled logged values resolve through the snapshot log of the prototype | applied: table snapshots in the change set and in lineage.schemas; cross_item.ids.snapshot_id names it |
| PP-LN-2 | schema/platform_changes.yaml, stage_runs | More fields: the game, a planned flag for a skip decided from the run records, the count of declared files not at the commit, and on every input its source (partition or raw file with address). One stored document per code version and per config hash. | The sample test needs each of them: the source to walk, the documents to open a version id. | measured: results/platform_test/lineage.json#run_records - 13 of 13 version ids open to their parts | applied: stage_runs gains game_id, planned and n_code_files_not_at_commit, every input names its source, and table version_documents holds the parts of a code version and of a config hash |
| PP-LN-3 | schema/platform_changes.yaml, stage_outputs | The input list holds the source of every input: for the game row its partition, for an ingest the raw pull and the address of the rows in the file. The row count is named n_rows in the prototype manifests. | Items 2 and 4 named the game table without a key and the source of an ingest as raw_file without a file: neither could be walked. | measured: tests/platform/test_lineage.py - an ingest manifest without a pull does not resolve (raw_file_not_registered) | applied: stage_outputs.inputs names the source of every input and the row count is n_rows |
| PP-LN-4 | the events and state_transitions rows of lineage.schemas and schema/platform_changes.yaml | Four columns the rows resolve without: a version id and a source reference on events, a second event column and a supersedes column on transitions. | An event reaches its play row through the source's play id and the manifest; a transition through its one event column. Agrees with PP-PV-1 and PP-PV-2. | measured: results/platform_test/lineage.json#sample_test - 179 of 179 sampled events and 193 of 193 sampled transitions resolve | applied: events carries no version id and no source reference for lineage; state_transitions has one event column and no supersedes value from a re-pull (column_redefinitions of the change set) |
| PP-LN-5 | item 4, ALG-PV-1 (what a new pull is compared with) | Compare a new pull with the version under the current pointer, not with the version of the last pull row. | After a failed run the pull row is written and the pointer is not. The same bytes registered again are then "no change" and nothing runs: the correction is stuck. | measured: results/platform_test/lineage.json#run_records - after the forced failure the retry with the same bytes ran 0 stages | applied: to the spec, ALG-PV-1 step 6 and rule X-13. The prototype of item 4 still compares with the last pull row (FU-3 of the change set). |
| PP-LN-6 | item 4, the runner (new partitions counted by walking the lake) | Count from the writes, or drop the count. | The walk grows with the lake and sits in no run record. This item keeps a list in its lake class instead. | measured: private profile of the first build - 1.4 s of 28.6 s in the walk; run records hold 93 % of the wall time with the list, 89 % without | follow_up: FU-4 of the change set (code of the runner, not spec) |
| PP-LN-7 | tools/specgen/platform/dplib.py and the layout of the stages | The pass name and the source name belong in dplib.py. In production one module per stage. | Every stage now names fold_all.py because the pass name of every partition path is defined there: a change of the adapter re-keys the ingest of the game list. | measured: results/platform_test/lineage.json#graph - 13 of 13 stages declare fold_all.py | follow_up: FU-4 of the change set (layout of the production stages) |
| PP-LN-8 | item 2, the game gate row (the state version stored in the row) | Keep the state version of a gate row in the catalogue, not in the row. | It is the key of another output. A comment in the harness gives the fold a new key and the same content, and through this column every gate row new content. | measured: results/platform_test/lineage.json#selective_rerun - harness file changed: 148 outputs with the same content under a new key, 37 with new content, all gate rows | open: FU-5 of the change set. Recommended yes; the prototype stores the column. |
| PP-LN-9 | item 2, the log of served values | Log the variant and keep the types of the entity keys. | The variant has to be found again by trying each until the binding hash matches; keys logged as text cannot be used to ask the same value again. | measured: tests/platform/test_lineage.py - a logged value is found again through its handle, not through its keys | applied: column variant and typed entity keys of metric_value_log in the change set. The log of the prototype writes the variant since the integration; its entity keys are still text. |
| PP-LN-10 | item 4, the play-row table | Store the row hash at the 16 characters of every other id. | It is the largest lineage column: 637,802 of 8,584,263 partition bytes. | measured: results/platform_test/lineage.json#overhead | open: FU-6 of the change set, decided with OQ-DP-LN-4 |

## 7. Item 4. Play-by-play corrections

**The ask.** Play-by-play corrections pulled again and propagated (Aldemir, 19 Oct).

- **Now exact.** Pull, version and diff, matched on the source's own play id. A full re-fold with a change set by row identity. Re-score by declared inputs. A stat correction for every value already shown. As-of reads that never change for the past.
- **Proved.** 876 of 876 synthetic corrections on 37 games: the incremental result equals a clean build (7,884 files, 0 unequal). A median of 1.1 % of a game's derived rows changes (the size of the change set); the run rewrites a median of 98 % of them, because a stage that runs writes its whole partition.
- **Open.** 216 of the 876 corrected versions fail the game gate and would be withdrawn, not served: the score kinds, whose game record is not corrected with them (OQ-DP-PV-5). stat_corrections does not hold what the query layer serves (ACC-DP-PV-9, failed). No real correction is held: all 876 are synthetic (ACC-DP-PV-8). The clock-overlap wording of R-SY-20 is false as written (253 of 876 trials change rows after the changed range) and needs the reworded row (OQ-DP-PV-3).
- **Live rows sharpened or split:** R-SY-20, R-SY-15.

### 7.1 Requirement rows

In the format of the live requirements, ready to paste. The last column is the inbox reference.

| ID | Tier | Requirement | Product | Unit | Exceptions | Test | Inbox ID |
|---|---|---|---|---|---|---|---|
| R-SY-20 | Shall | **Priority.** Play-by-play is pulled again after a game on a fixed schedule. Every pull is stored; every distinct content is a version; two versions are diffed play by play. After a change the game is re-folded whole, the rows that differ from the old output are written as a change set, and only stages and metric values whose declared inputs changed are re-run. No row that ends before the earliest changed instant differs. A corrected version passes the game gate again before anything of it is served. Kept from the live row, word for word in meaning and not designed further by this pack: the official box score is pulled again every box_repull_interval_days for processed games; every box pull is stored as a version with a content hash; a box stat that changes is logged with its old and its new value; outputs that depend on a changed version are re-run within rerun_within_days. | pbp_versions, pbp_version_pulls, pbp_diffs, change_sets, stat_corrections | s; count; days | A change in cosmetic fields only (pbp_versions.params field_classes) makes a new version and re-runs nothing below the parse. Three departures from the letter of the live row, each stated: the clock-overlap rule is replaced by the change set and declared inputs (OQ-DP-PV-3); the official-box clauses and the 7-day bound are carried over but have no design, no prototype and no test here (ACC-DP-PV-10, OQ-DP-PV-8); stat_corrections holds served metric values that moved, not raw box cells (N-DQ-22 says why). | Synthetic corrections of eight kinds on every held game (ALG-PV-6): the incremental result equals a clean full build, 0 changed rows end before the earliest changed instant, the old version is unchanged and readable, the changed rows resolve to the new pull, and the gate status of every corrected version is reported. For the official box and the re-run bound: 100 % of box diffs logged and every dependent output re-run within rerun_within_days (the live test; not yet testable). | 013 (sharpens R-SY-20) |
| N-SY-27 | Shall | The clause of R-SY-20 that the live text merged in from R-SY-12 (every pull stored as a version with a content hash), made exact. Every pull of play-by-play is stored before parsing with its body, the sha256 of the body, every response header and the fetch time. The version id is the hash of the canonical play rows in file order; a pull whose content equals the current version makes no new version and re-runs nothing. | raw_pulls, pbp_version_pulls, pbp_versions | n/a | A "not modified" answer to a conditional request stores the pull without a body and keeps the version. | Registering the same file twice gives two pulls, one version and 0 new partitions. Every held pull has its headers stored, or is counted as a pull without headers. | 013 (splits R-SY-20) |
| N-SY-23 | Shall | Two versions of a game are diffed on the source's own play id: plays added, removed, changed (field by field with old and new value), moved inside their second, and re-keyed. Every changed field has a class (cosmetic, timing, attribution, structural) and the diff names the earliest changed instant. | pbp_diffs; the summary columns of pbp_version_pulls | count | A source play id that appears twice in one pull is break ID-01; the rows are matched by id and occurrence. | For every synthetic correction the diff reports exactly the edit that was made (kind, play, fields) and nothing else; the source play id is unique in every held pull, or the duplicates are counted. | 013 (new) |
| N-SY-24 | Should | A finished game is pulled again repull_offsets_days after its end and then once in the season sweep. A pull is skipped when the source answers "not modified" to the stored ETag. | the pull schedule; schedule_slot on every pull | days | A game whose pbp_status is not ok is pulled again at every slot until it is. | Every processed game has a pull in each due slot; a slot missed by more than a day is listed. | 013 (new) |
| N-SY-25 | Shall | A correction between versions never edits a stored row. The new state is the fold of the corrected version (a new state_version); the change set against the old output lists every row inserted, retracted, changed or renumbered, by row identity and content. A correction that happened inside the game is one version's own T18 transition, not a new version. | a new state_version; change_sets per table | count | none | For every synthetic correction: applying the change set to the old output gives the new output (0 rows differ), and the new output equals a clean full build. | 013 (splits R-SY-15) |
| N-SY-26 | Shall | Consumers never lose the past. The old version stays on disk and readable; a session opened as of a time before the correction returns exactly what it returned before the correction was ingested; the current pointer moves forward only by appending. | current_pointers; the as-of session | n/a | none | File hashes of every old partition are equal before and after the correction; metric values of an as-of session before the correction are equal before and after. | 013 (new) |
| N-DQ-22 | Shall | Every served metric value that differs between the snapshot before and after a correction is written to stat_corrections with old and new value. Served means what the entry point of item 2 answers: every bound id and variant, the official box first, the game gate applied; a value that is withdrawn because the corrected game fails the gate is a correction too. Whether a product had shown the old value is not stored in the row: view v_stat_correction joins the log of served values at read time, so a value shown after the row was written is still found. One table for both causes of a correction: an official box stat is served as a metric value, so a re-credited box stat is a row here with its old and new value (the live R-SY-20 lands box re-credits in the table of this name). | stat_corrections; view v_stat_correction | per metric | A box stat that no registry id serves has no row here; it stays in the diff of the two box versions, which this pack does not design (OQ-DP-PV-8). Season-grain values move with their games and are not written as rows in 0.1.1; a season answer that binds a changed partition carries a new snapshot id. | For one synthetic correction on every held game: the stat_corrections rows equal the set of answers of the game grains (team_game, player_game, game) that differ between the session before and the session after, withdrawn values included; a served value that did not move has no row; 0 rows for a cosmetic change. For every synthetic correction: the rows the stage writes equal the values that differ between the lake before and a clean build of the corrected file. | 013 (splits R-SY-20) |

| Row | Test data | Acceptance rows |
|---|---|---|
| R-SY-20 | 37 held games x 8 kinds x synthetic_trials_per_game_kind trials; no second pull of any official box is held | ACC-DP-PV-3 (met), ACC-DP-PV-4 (met), ACC-DP-PV-5 (met), ACC-DP-PV-7 (met), ACC-DP-PV-10 (not yet testable) |
| N-SY-27 | 37 held pulls (2 of them were saved without headers) | ACC-DP-PV-1 (met) |
| N-SY-23 | 37 held games; the synthetic corrections | ACC-DP-PV-2 (met) |
| N-SY-24 | the pull log, once real re-pulls exist | ACC-DP-PV-8 (not yet testable) |
| N-SY-25 | the synthetic corrections | ACC-DP-PV-3 (met) |
| N-SY-26 | the synthetic corrections | ACC-DP-PV-5 (met), ACC-DP-PV-6 (met) |
| N-DQ-22 | the synthetic corrections; every bound id and variant of the query layer at the game grains | ACC-DP-PV-9 (**failed**) |

### 7.2 Design decisions

| Decision | Question | Choice | Why |
|---|---|---|---|
| DD-PV-1 | What is a version of a game's play-by-play? | The hash of the canonical JSON of the parsed play rows, in file order. | Equal version = equal content the pipeline can see; a reverted correction returns to the old id and to outputs that already exist. |
| DD-PV-2 | How is a play matched across two versions? | By the source's own play id (and occurrence), with a second pass that pairs an unmatched removed and added play of the same period, type, side, players and score value within rekey_clock_tol_s as re-keyed. | The play id is the upstream counter: a clock correction keeps it, so the diff says changed. Not proven on a real re-pull: we hold none (OQ-DP-PV-1). |
| DD-PV-3 | How is the state rebuilt after a change? | Fold the whole game from the corrected version, then diff against the old output. | Exact by construction: the incremental result IS a full rebuild of the fold. What has to be proven incremental is the downstream skip. |
| DD-PV-4 | What is re-scored after a change? | A stage re-runs when the hash of a slice it declares changed; a metric value is recomputed when a row of its grain view for its keys is in a change set. | The rule of R-SY-12 ("tables that used a changed value") made exact. The clock survives as a check: nothing before the change may differ. |
| DD-PV-5 | How are ordinals kept from spreading a change to the end of the game? | Ordinals stay stored columns; no id holds one; a row whose only difference is an ordinal is renumber in the change set; a stage that reads boundaries but not numbers declares a slice without the ordinal columns. | Rule X-4. |
| DD-PV-6 | When is a finished game pulled again? | 1 day, 8 days and 30 days after the game, then a season sweep; conditional on the ETag where the source honours it. | Three calls per game, placed just after the windows in which the official statistics may change. |
| DD-PV-7 | What happens to a number that was already shown? | The new value is served, the change is a stat_corrections row, and the row is marked when a product had shown the old value. A stored report keeps its snapshot id and can be re-opened as it was. | R-SY-12 asks that published outputs are rebuilt and marked. |

<details><summary><b>Options not taken (13), each with the reason</b></summary>

| Decision | Option | Why not |
|---|---|---|
| DD-PV-1 | The hash of the response bytes. | A change of white space or key order at the source would be a correction with an empty diff. The body hash is kept on the pull, where it belongs. |
| DD-PV-1 | The canonical rows sorted by play id. | Order inside a second is content: the last tie-break of the order rule ORD-03 reads it, so two rows that swap can change the state. |
| DD-PV-2 | By the provider's surrogate row id. | It is assigned in the provider's own order (equal to the play-id order in 2 of 37 files) and may change when the provider ingests a game again. |
| DD-PV-2 | By position in the file. | One inserted play shifts every later row: the diff would report hundreds of changes. |
| DD-PV-3 | Re-fold only from the earliest changed instant, starting from the stored state before it. | A game folds in a median of 0.06 s; a second code path that must equal the first is risk without gain at this tier. |
| DD-PV-3 | Reverse the old events and apply the new ones (event-sourcing reversal). | The fold is not written as reversible steps. |
| DD-PV-4 | Everything whose clock range overlaps the changed range (R-SY-20 as written). | Measured on 36 games: a 1-point score fix changes 1.6 % of segment rows, but they span 75 % of the game clock and reach the final horn in 100 % of trials; a re-credited foul reaches the horn in 100 %. The window is most of the game and still says nothing about which tables are touched. |
| DD-PV-4 | Rebuild every table of the game. | Correct and cheap at this tier, but it proves nothing about what a correction touched and will not carry to the video tier. |
| DD-PV-5 | Store no ordinal; number rows in the view. | possession_id is an integer key in 23 table specs and the state machine stores possession_seq as a dimension; removing them is a larger change than this baseline may propose. |
| DD-PV-5 | Treat a renumbered row as changed. | Measured: 18.5 % of 1-second clock fixes renumber possessions to the final horn; every later possession would count as corrected. |
| DD-PV-6 | Every day for 30 days. | 30 calls per game against a call budget of about 1,000 (978 calls were left on 19 Oct); corrections follow the one-week reporting window. |
| DD-PV-6 | Only the first pull. | A published final score was wrong for two days in a known case; statistics may be changed within a week. |
| DD-PV-7 | Serve the new value and keep nothing. | A reader cannot tell a correction from a bug, and a backtest could read a value that was not known at the time (D19). |

</details>

### 7.3 Schemas

| Table | Change | Grain and key | Columns (all of a new table; those this item names of an existing one) | Why, or note |
|---|---|---|---|---|
| `pbp_plays` | new | one row per play row of one play-by-play version (the parsed pull, in canonical form; licensed)<br>key: `source`, `game_id`, `pbp_version_id`, `file_index` | `source`, `game_id`, `pbp_version_id`, `file_index`, `source_play_id`, `occurrence`, `period`, `seconds_remaining`, `source_order_index`, `row_sha256`, `fold_input_sha256`, `body` | The parsed play rows of one version, one row per play in file order. The diff, the hash of the fold input and row-level lineage read these rows; without the table a derived row can only point at a whole raw file. |
| `pbp_versions` | new | one row per distinct content of a game's play-by-play from one source<br>key: `source`, `game_id`, `pbp_version_id` | `source`, `game_id`, `pbp_version_id`, `plays_sha256`, `fold_input_sha256`, `n_plays`, `n_duplicate_source_ids`, `first_pull_id`, `known_at_utc`, `canonical_rule`, `n_rows_out_of_clock_order`, `fields_without_class` | One row per distinct content of a game's play-by-play. Two pulls with the same rows are one version, so a pull that changed nothing costs no rebuild and a reverted correction returns to the old id. |
| `pbp_version_pulls` | new | one row per pull of a game's play-by-play (the version timeline of the game)<br>key: `pull_id` | `pull_id`, `source`, `game_id`, `fetched_at_utc`, `schedule_slot`, `http_status`, `body_sha256`, `etag`, `pbp_version_id`, `prev_pbp_version_id`, `is_change`, `diff_id`, `n_added`, `n_removed`, `n_changed`, `n_moved`, `change_class` | Which pull saw which version, and when. It is the record-time axis of a game's play-by-play: an as-of session reads it to say which version was current at a time. |
| `pbp_diffs` | new | one row per changed field of one play between two versions (added and removed plays have one row with field = "\*")<br>key: `diff_id`, `source_play_id`, `occurrence`, `field` | `diff_id`, `game_id`, `from_pbp_version_id`, `to_pbp_version_id`, `source_play_id`, `occurrence`, `change_kind`, `field`, `field_class`, `old_value`, `new_value`, `period_old`, `seconds_remaining_old`, `period_new`, `seconds_remaining_new` | The difference of two versions play by play (rows added, removed and changed, by field class). It says what the source changed before anything is folded again, and it is what a correction report shows. |
| `change_sets` | new | one row per row of a derived table that differs between two outputs of the same stage and game<br>key: `change_set_id`, `row_id` | `change_set_id`, `table_name`, `game_id`, `pass`, `from_output_key`, `to_output_key`, `row_id`, `op`, `old_row_hash`, `new_row_hash`, `dimension`, `period`, `game_clock_ds`, `before_earliest_change` | The rows of one derived table that differ between two outputs, by row identity and content. It replaces the clock-overlap rule of R-SY-20 and a supersedes column: the link from an old row to its new form lives here, not in a content partition. |
| `stat_corrections` | new | one row per served metric value that differs between two snapshots<br>key: `stat_correction_id` | `stat_correction_id`, `metric_id`, `grain`, `game_id`, `team_id`, `player_id`, `old_value`, `new_value`, `old_n`, `new_n`, `from_snapshot_id`, `to_snapshot_id`, `cause_diff_id` | One row per served value that moved between two snapshots. A product that showed the old number finds the new one and the reason. Served means what the entry point answers (N-DQ-22). The live R-SY-20 lands box re-credits in a table of this name with columns (stat, old, new, seen_utc, source); an official box stat is served as a metric value, so a re-credited box stat is a row here, and seen_utc is record time, which lives in the catalogue (rule X-6). A box stat that no registry id serves has no row here (OQ-DP-PV-8). In 0.1.1 the prototype fills the table from stand-in expressions, not from the entry point (ACC-DP-PV-9, failed; follow-up FU-2). |
| `state_corrections` | kept | as `schema/tables` | `correction_id`, `target_table`, `target_row_key`, `raw_value`, `corrected_value` | corrections made by review inside one version (R-SR-15); a re-pull correction is a new version, not a row here |

| View | Layer | Grain | Reads | Columns this item names | Why |
|---|---|---|---|---|---|
| `v_version_timeline` | catalogue | one row per (game, play-by-play version, interval of record time in which it was current) | `pbp_version_pulls`, `pbp_versions` | `source`, `game_id`, `pbp_version_id`, `current_from_utc`, `current_to_utc`, `first_pull_id`, `n_plays` | Which play-by-play version of a game was current in which interval of record time. It answers what we knew at a given time. |
| `v_stat_correction` | catalogue | one row per stat_corrections row | `stat_corrections`, `metric_value_log` | `stat_correction_id`, `metric_id`, `grain`, `game_id`, `team_id`, `player_id`, `old_value`, `new_value`, `old_n`, `new_n`, `from_snapshot_id`, `to_snapshot_id`, `cause_diff_id`, `was_published` | stat_corrections with was_published: whether a product had shown the old value. Joined from the log of served values when the view is read (the lineage handle of the old value is in metric_value_log). A stored flag would be wrong after the fact: the key of the partition does not name the log, so a value shown after the partition was written would stay unmarked (rule X-2, rule X-14). |

Types, null rules and the definition of every column: `schema/platform_changes.yaml` (proposed, not applied).

**State dimensions the stages below the fold read:** `score_home`, `score_away`, `team_fouls_home`, `team_fouls_away`, `player_fouls`, `possession_team`, `possession_seq`, `chance_seq`, `flow_state`, `team_control`, `lineup_home`, `lineup_away`, `timeouts_left_home`, `timeouts_left_away`.

### 7.4 Algorithms

Exact, numbered steps. Open one to read it.

<details><summary><b>ALG-PV-1. Registering a pull and finding its version (8 steps)</b></summary>

1. Store the response before parsing: body, sha256 of the body, every header, fetch time, request key (the raw store's manifest line). pull_id = pl- id of (source, endpoint, request key, fetch time, body sha256).
2. Parse the body into the list of play rows. Keep file order. For each row: file_index, source_play_id, occurrence (count of earlier rows with the same play id), source_order_index (count of earlier rows with the same period and seconds remaining).
3. plays_sha256 = sha256 of the canonical JSON of the list of rows. pbp_version_id = pv- id of (source, game id, plays_sha256).
4. Each row gets fold_input_sha256 = sha256 of the canonical JSON of its leaf fields of class structural and attribution (field_classes). fold_input_sha256 of the version = sha256 of the canonical JSON of the list of those row hashes in file order. It is computable from the stored pbp_plays columns alone, so it is the input key of the first stage below the parse.
5. If the version is new: write pbp_plays for it and a pbp_versions row with known_at_utc = this pull's fetch time. Otherwise write neither.
6. Write the pbp_version_pulls row: this version, the previous current version, is_change. The previous current version is the one under the current pointer of pbp_plays, not the version of the last pull row: after a failed run the two differ, and the same bytes registered again would be read as no change (rule X-13). When is_change: run ALG-PV-2 and fill diff_id and the counts.
7. Count rows with occurrence > 0 as break ID-01. Count rows that are out of (period, clock) order in the file, and leaf fields that field_classes does not list (treated as structural, so nothing is silently skipped).
8. A "not modified" answer has no body: store the pull row with its status and ETag, write a pbp_version_pulls row that keeps the current version, parse nothing.

</details>

<details><summary><b>ALG-PV-2. The diff of two versions (7 steps)</b></summary>

1. Key every row of both versions by (source_play_id, occurrence).
2. Keys only in the newer version: added. Keys only in the older: removed.
3. Second pass over added and removed: pair a removed and an added row when period, play type, side, the set of participant ids and the score value are equal and the clocks differ by at most rekey_clock_tol_s; when exactly one such pair exists for a row, both become one re-keyed row. Otherwise they stay added and removed.
4. Keys in both: compare the canonical JSON of every leaf field (dotted paths; a list of objects is compared element by element in order). Each differing leaf is one pbp_diffs row with old and new value and the class of the field.
5. Moved (class structural): a row that is in both versions and in the same second in both, whose rank among the rows of that second that are in both versions differs. An inserted or removed neighbour moves nobody.
6. earliest changed instant = the smallest (period, seconds elapsed in the period) over the old and new positions of every row that is added, removed, moved, re-keyed or changed in a field of class structural or attribution; none when every change is cosmetic or timing. The latest changed instant is the largest of the same set; the two bound the changed clock range.
7. change_class of the diff = the highest class present, in the order cosmetic, timing, attribution, structural. diff_id = df- id of (older version, newer version).

</details>

<details><summary><b>ALG-PV-3. From a diff to what is touched (4 steps)</b></summary>

1. Predicted dimensions (an upper bound, from predicted_dimensions): the union over the changed fields; an added, removed, moved or re-keyed play predicts every dimension the play-by-play fold writes.
2. Predicted stages: every stage of the stage graph that declares a field of a changed class or, transitively, a table written by a predicted stage.
3. The prediction is a report and a check, not the mechanism: what actually re-runs is decided by slice hashes (ALG-LN-1), what actually changed by the change set (ALG-PV-4).
4. Check: the dimensions with at least one change-set row are a subset of the predicted dimensions; a miss is a fault in field_classes or predicted_dimensions.

</details>

<details><summary><b>ALG-PV-4. Re-fold and change set (8 steps)</b></summary>

1. If fold_input_sha256 of the new version equals that of the old: stop; no stage below the parse has a new input key.
2. Run the pipeline of the stage graph for the game by ALG-LN-1. events_from_pbp gets a new key and runs on the whole game; state_fold and each later stage run only if one of their slice hashes changed. A slice whose order is content (the transitions a possession stage walks) is hashed as an ordered list without the order columns; a stage that reads boundaries but not numbers reads an ordinal dimension as a mark, not as a value.
3. For each table with a new output key: join old and new rows on row id (cross_item.ids). insert = id only in the new; retract = id only in the old; for ids in both compare the row hash over the non-ordinal columns: different = change; equal but an ordinal column differs = renumber; equal = untouched (no row).
4. For state_segments rows of the ordinal dimensions (ordinal_dimensions) the value is the ordinal: a row whose id, from key and to key are equal and whose value differs is renumber.
5. Mark before_earliest_change on every change-set row whose interval ends before the earliest changed instant. The count must be 0 (the fold is causal).
6. The link from an old row to its new form is the change-set row: the same row_id under from_output_key and to_output_key. No supersedes value is written into a content partition: a clean build of the corrected version has no old version to name, so such a column would make the incremental result differ from the clean build (rule X-1; proposal PP-PV-2). An inserted row has no old form.
7. Append the pointer lines (reason pbp_correction, known_from_utc = the new version's known_at_utc). The old partitions are not touched. When the new version is one seen before (a reverted correction), every stage finds its key, nothing is written, and the pointers move back by appending.
8. Check: the old output with the change set applied equals the new output (0 rows differ).

</details>

<details><summary><b>ALG-PV-5. Re-scoring metric values (6 steps)</b></summary>

1. Bind two snapshots: the one current before the correction and the one after.
2. Moved columns: for every change-set row with op insert, retract or change of a table a grain view reads, the columns whose value differs between the old and the new row (every column for an insert or a retract). A renumber moves only the ordinal column.
3. A binding declares the columns it reads, by role: of its own row, of the team row of a player, of the other team's row. A value (binding, key) is affected when one of the columns it reads moved on the row of that role. Recompute the affected values in both snapshots; no other value is computed.
4. Write a stat_corrections row for each key whose value or n differs. The row holds nothing of the log of served values: was_published is a column of view v_stat_correction (the lineage handle of the old value is in metric_value_log), computed when the view is read. The key of the partition does not name the log, so a stored flag would stay false for a value shown after the partition was written (rule X-2).
5. Check (the proof of "untouched"): recompute every binding for every key of the game in the snapshot before, and in a clean build of the corrected file (not in the lake the incremental run wrote: a stage of that lake that served a stale row would agree with itself); the set of differing values equals the stat_corrections rows.
6. Check against what is served: open the session before and the session after in the query layer, ask every bound id and variant at the game grains, and list the answers that differ, withdrawn values included (query_layer.served_corrections). The stat_corrections rows must equal that list. In 0.1.1 the stage still scores stand-in expressions over the fold's box rows (follow-up FU-2), so this check fails and is reported (ACC-DP-PV-9).

</details>

<details><summary><b>ALG-PV-6. The eight synthetic corrections (12 steps)</b></summary>

1. For each game, kind and trial t = 0 .. synthetic_trials_per_game_kind - 1: seed a generator with the text "&lt;synthetic_seed>:&lt;game code>:&lt;kind>:&lt;t>"; list the eligible rows of the kind in file order; pick one uniformly. No eligible row: record not_applicable.
2. two_to_three - eligible: a made 2-point field goal of a file that holds a made three. Edit: score value 3, the shot range value of a made three of the same file, +1 on the scoring side's score on this row and on every later row. Later = a row of a later instant, or a row of the same instant whose score for that side is at or above the score after the play (the source writes the score after the row).
3. remove_made_shot - eligible: a made field goal. Edit: delete the row; subtract its score value from the scoring side's score on every later row (same rule).
4. insert_turnover - eligible: a row of a side in control with a live ball (a defensive rebound). Edit: insert after it a turnover row of that side (the commonest turnover play type of the file), same period and clock, same scores, one on-floor player of the side as participant, a new play id above the largest of the file, made-up text.
5. recredit_rebound - eligible: a rebound row with one participant and at least one other on-floor player of the side. Edit: replace the participant by the on-floor teammate with the smallest different player id.
6. insert_substitution - eligible: a personal-foul or team-timeout row with a side, where the side has a player seen on the floor elsewhere in the game and not on the floor now. Edit: insert a sub-out row (the on-floor player with the smallest id) and a sub-in row (the bench player with the smallest id) after it, with the same period, clock and scores and made-up text in the source's in / out wording. The source's on-floor list is the lineup at the start of an instant: the two players are swapped in the rows of every later instant, up to and with the instant of the next substitution row that names either.
7. clock_move - eligible: a rebound or turnover row whose previous row in the file has at least clock_move_s more seconds remaining. Edit: add clock_move_s to its seconds remaining and write the matching clock text.
8. swap_in_second - eligible: two rows next to each other in the file with the same period and seconds remaining. Edit: swap them.
9. foul_changes_team - eligible: a personal foul row with a side. Edit: negate the home flag, set the team and other-team fields (id, label, conference, seed) to those of a row of the other side, replace the participant by the on-floor player of the other side with the smallest player id.
10. Each edit is applied to a copy of the rows in memory; the corrected file is written only under the private scratch root. The corrected file is registered as a new pull with a fetch time repull_offsets_days[0] after the first. The generator also returns the list of what it edited (rows added, removed, moved, and the changed fields per row): the diff must equal it. The game record is not edited: a correction that moves the score leaves the final score of the stored game row as it was.
11. Control, control_trials_per_game per game: cosmetic_only - the win-probability value of one row is changed. Expected: a new version, the same fold_input_sha256, no stage below the parse, 0 change-set rows, 0 stat corrections.
12. Revert, once per game: after the first correction the original file is registered again. Expected: the old version id, 0 new content partitions, the old snapshot id.

</details>

<details><summary><b>ALG-PV-7. The four checks of a correction (7 steps)</b></summary>

1. Build A: the original version, pipeline run into a lake. Build B: the corrected version registered into the same lake (incremental, ALG-PV-4 and ALG-PV-5). Build C: the corrected version alone, into an empty lake (clean full build).
2. (a) Equality: for every table, output key, content_hash and file hash of B's current partition equal C's. Any difference fails. The files of a table whose stage B skipped are compared too: they are the proof of "untouched".
3. (b) Reach: per table rows changed = inserts + retracts + changes (renumbers counted apart); share of rows changed = rows changed / rows in the union of old and new ids. That is the size of the change set, not the compute: a stage that runs, runs on the whole game and writes a whole partition (DD-PV-3). The compute is reported apart: stages run, stages skipped by key, and the share of derived rows rewritten = rows of the tables whose stage ran / all derived rows. before_earliest_change must count 0. Rows that start after the latest changed instant are counted as well: the letter of R-SY-20 would allow none.
4. (c) The past: file hash of every partition of A is the same before and after B; a session as of a time before B's fetch time returns the snapshot id and the first_bindings values of A.
5. (d) Lineage: every insert and change row of every change set resolves by ALG-LN-2 to B's pull; no retracted row is in B's current partitions.
6. Gate: run the game gate of item 1 (ALG-TN-4) on the corrected version with the stored game row. A version that fails is withdrawn from every product, whatever its change set says. The two synthetic score kinds change the running score and leave the game row as it was, so they end as broken_score; the same version is gated once more with the final score of the game row set to that of the corrected rows, which is what a pull of the game record in the same slot would give (OQ-DP-PV-5).
7. Report per kind: trials, not_applicable, (a) pass count, the distribution of the share of rows changed per table (minimum, quartiles, maximum) and of the share rewritten, stages run and skipped, the gate status of the corrected version, the share of trials whose change set reaches the last transition, dimensions touched, new breaks caused.

</details>

<details><summary><b>ALG-PV-8. Reading as known at a time u (3 steps)</b></summary>

1. For each game: the version current at u = the pbp_version_id of the pull with the largest fetched_at_utc &lt;= u. No pull before u: the game is not known at u and gives no rows.
2. Bind the session to the outputs built from those versions under the logic asked for (the current code and config unless pinned), by ALG-QL-1; an output that is not built is an error.
3. A model or backtest that must not see the future passes u = the decision time (D19); nothing after u can enter, because nothing after u is bound.

</details>

### 7.5 Parameters

| Parameter | Value | Unit | Why | Evidence |
|---|---|---|---|---|
| `repull_offsets_days` | 1, 8, 30 | days after the game | One day catches the first clean-up; eight days is just past the one-week window in which official statistics may be changed; thirty days catches late fixes. | published: College Sports Communicators summary of the NCAA statistics policy (a change is reported within one week and confirmed within 10 days), opened 11 Nov 2026; the current NCAA wording is not checked yet (OQ-DP-PV-2) |
| `field_classes` | `structural`: period, secondsRemaining, playType, isHomeTeam, teamId, team, homeScore, awayScore, scoringPlay, shootingPlay, scoreValue, playText, sourceId, source_order_index<br>`attribution`: participants[].id, shotInfo.shooter.id, shotInfo.made, shotInfo.range, shotInfo.assisted, shotInfo.assistedBy.id, shotInfo.location.x, shotInfo.location.y, onFloor[].id, onFloor[].team<br>`timing`: wallclock<br>`cosmetic`: id, clock, homeWinProbability, participants[].name, onFloor[].name, shotInfo.shooter.name, shotInfo.assistedBy.name, gameId, gameSourceId, gameStartDate, season, seasonType, gameType, tournament, conference, teamSeed, opponentId, opponent, opponentConference, opponentSeed | field paths of a play row | The class of a field is set by who reads it: structural and attribution fields are read by the fold or the box stages; timing only by the clock map; cosmetic by no stage. playText is structural because the fold reads the free-throw number, the substitution direction and the challenge outcome from it. | measured: every leaf field of 17,798 play rows of 37 pulls has a class (0 without one); a change of a cosmetic field re-ran 0 stages in 37 of 37 control trials and 0 dimensions changed outside the prediction in 876 trials (results/platform_test/pbp_versions.json, keys versions, stat_corrections and reach) |
| `predicted_dimensions` | `score_fields`: fields = homeScore, awayScore, scoreValue, scoringPlay; dimensions = score_home, score_away<br>`participant_fields`: fields = participants[].id; dimensions = player_fouls, lineup_home, lineup_away<br>`floor_fields`: fields = onFloor[].id, onFloor[].team; dimensions = lineup_home, lineup_away<br>`any_other_structural`: fields = period, secondsRemaining, playType, isHomeTeam, teamId, team, playText, source_order_index; dimensions = all<br>`shot_fields`: fields = shotInfo.shooter.id, shotInfo.made, shotInfo.range, shotInfo.assisted, shotInfo.assistedBy.id, shotInfo.location.x, shotInfo.location.y; dimensions = none | field group to state dimensions | An upper bound on the dimensions a changed field can move; a score field moves only the two scores, a re-credited foul only player fouls. | measured: 876 trials on 37 games, 0 with a changed dimension outside the prediction; a made 2 to 3 touched score_home or score_away only (111 of 111), a re-credited rebound no dimension (108 of 108), an inserted substitution a lineup dimension only (results/platform_test/pbp_versions.json, key reach and per_kind) |
| `ordinal_dimensions` | possession_seq, chance_seq | state dimensions | Their values are counters: an inserted or removed change of control shifts every later value by one without changing what happened. | measured: with the two dimensions read as ordinals 0 of 111 two-second clock fixes change a state row at the last transition, and 14 of 111 renumber rows up to it; after an inserted turnover it is 7 against 79 of 108 (results/platform_test/pbp_versions.json, key per_kind) |
| `ordinal_columns` | `events`: order_index, source_order_index<br>`state_transitions`: order_index<br>`state_segments`: from_order, to_order<br>`possessions`: possession_id<br>`chances`: chance_id<br>`lineup_stints`: stint_num | columns per table | A row whose only difference is one of these columns is renumber in the change set (rule X-4). The order columns of an instant shift when a row is inserted in that instant; the numbers of possessions, chances and stints shift to the end of the game. The names are those of schema/tables (possessions.possession_id and chances.chance_id are the numbers inside the game; the identities are possession_key and chance_key). chances.chance_number, the number inside the possession, is an ordinal too; the prototype does not store it. | measured: an inserted turnover renumbers a median of 35.5 possession rows and 85.5 segment rows and changes a median of 2 and 25 (results/platform_test/pbp_versions.json, key per_kind.insert_turnover) |
| `box_repull_interval_days` | 7 | days | The live R-SY-20 pulls the official box again weekly for processed games. Carried over unchanged; nothing in this pack runs on it. | requirement: R-SY-20 (the box weekly for processed games) |
| `rerun_within_days` | 7 | days | The bound the live R-SY-20 gives for re-running outputs that depend on a changed version. Carried over unchanged; no schedule runs under the freeze, so nothing measures it yet. | requirement: R-SY-20 (dependent outputs re-run within 7 days) |
| `rekey_clock_tol_s` | 5 | s | A play that comes back under a new id after a re-ingest is the same play when everything but id and a few seconds of clock is equal. | assumed: no real re-ingest is held; set from the first real diff that shows a removed and added pair (OQ-DP-PV-1) |
| `synthetic_trials_per_game_kind` | 3 | trials | Three rows per game and kind: 108 to 111 trials per kind over the held games. | measured: 876 trials ran (12 had no eligible row, all in the one-sided game P03); a kind has a median of 34 to 244 eligible rows per game (results/platform_test/pbp_versions.json, key per_kind) |
| `control_trials_per_game` | 1 | trials | One cosmetic change per game shows that a change no stage reads re-runs nothing; one revert per game shows that a reverted correction returns to outputs that exist. | measured: 37 control trials, 0 stages run, 0 stat corrections; 37 reverts, 37 back to the old version id with 0 new content partitions (results/platform_test/pbp_versions.json, keys stat_corrections and versions) |
| `synthetic_seed` | 20261111 | seed | A fixed seed makes every trial repeatable by game code, kind and trial number. | definition: the date of this pack |
| `clock_move_s` | 2 | s | The size of clock fix the lead's design names; the pilot's real fix was 1 s. | decision: lead's design of baseline 6 (a play's clock moves by 2 s); requirement: R-SY-15 names a real 1 s fix on a pilot game |
| `fold_time_per_game_s` | 0.08 | s | The number that decides DD-PV-3: a whole game re-folds faster than any bookkeeping for a partial fold. | measured: 0.08 s median over 37 games in results/platform_test/team_neutral.json (key timing; 0.06 s on an idle machine in the private research run of 11 Nov); 0.14 s median and 0.38 s largest for the fold stage with its two Parquet files in results/platform_test/pbp_versions.json (key timing), while other jobs shared the machine. The decision does not hang on the exact value: a clean build of every table of a game took a median of 0.33 s |

### 7.6 What the prototype measured

| Check | Result |
|---|---|
| Trials | 37 games x 8 kinds x 3 trials: 876 ran, 12 not applicable (no eligible row), 0 in error; plus 37 cosmetic controls and 37 reverts |
| (a) Incremental equals a clean full build | 876 of 876 trials; 7,884 Parquet files compared, 0 unequal; 1,809 table files were not rebuilt and are byte-equal to the clean build; old output plus change set equals new output in 876 of 876 |
| (b) Reach | 0 changed rows end before the earliest changed instant; 0 trials change a dimension outside the prediction. The clock-overlap wording of R-SY-20 does not hold: 253 of 876 trials change rows after the changed clock range and 367 reach the last transition |
| (c) The old version | 0 of 9,636 old files changed; 0 of 1,752 as-of sessions before the correction differ; 876 of 876 sessions at the correction see the new version |
| (d) Lineage of the changed rows | 195,527 of 195,527 changed rows resolve to the new pull, in at most 6 hops from the row to the raw pull (rule X-18; over the bound of 5, as ACC-DP-LN-10 says); 0 retracted rows still current |
| The game gate on the corrected version | 648 of 876 corrected versions pass the gate of item 1 and stay served; **216 fail it and are withdrawn** (12 `broken_attribution`, 216 `broken_score`, 648 `ok_with_gaps`); with the final score a pull of the game record would give: 12 `broken_attribution`, 864 `ok_with_gaps`. 12 trials ran on the game that failed the gate before |
| Versions | the same file twice: 37 of 37 games give 2 pulls, 1 version, 0 new partitions. A cosmetic change: a new version in 37 of 37, 0 stages run, 0 rows changed. A revert: back to the old version id in 37 of 37, 0 new content partitions |
| Diff | 913 of 913 diffs equal the edit made; 0 of 17,798 play ids of the source duplicated; 0 fields without a class |
| Re-score (the mechanism, on stand-in bindings) | the stat corrections equal the values that differ against a clean build of the corrected file in 876 of 876 trials; 11,753 of 144,912 values recomputed, 11,421 changed (6,527 of them in trials whose version the gate withdraws). Scored with stand-in expressions over the fold's box rows; not the values the query layer serves (ACC-DP-PV-9) |
| Compute | 3,095 stages run incrementally against 4,380 in clean builds (1,285 skipped). A stage that runs writes its whole partition: a median of 98 % of a game's derived rows is rewritten, while a median of 1.08 % changes |
| Time | incremental 0.32 s median against 0.25 s for a clean build of one game: at this tier the skip buys a proof of what is untouched, not time |

Per correction kind (rows changed = rows of the game's derived tables inserted, retracted or changed: the size of the change set; rows rewritten = rows of the tables whose stage ran: the compute):

| Kind | Trials | Not applicable | (a) equal to a clean build | (b) trials with a row before the change | (c) old files changed | (d) changed rows that resolve | Rows changed, median | Largest | Median below the events table | Rows rewritten, median | Versions the gate withdraws | Metric values recomputed, median |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `two_to_three` | 111 | 0 | 111 of 111 | 0 | 0 | 41,149 of 41,149 | 10.74 % | 21.4 % | 4.09 % | 98 % | 108 | 10.4 % |
| `remove_made_shot` | 111 | 0 | 111 of 111 | 0 | 0 | 75,313 of 75,313 | 11.36 % | 22.0 % | 5.01 % | 98 % | 108 | 26.3 % |
| `insert_turnover` | 108 | 3 | 108 of 108 | 0 | 0 | 33,710 of 33,710 | 1.10 % | 1.4 % | 1.26 % | 98 % | 0 | 17.3 % |
| `recredit_rebound` | 108 | 3 | 108 of 108 | 0 | 0 | 324 of 324 | 0.09 % | 0.1 % | 0.07 % | 89 % | 0 | 1.3 % |
| `insert_substitution` | 108 | 3 | 108 of 108 | 0 | 0 | 5,776 of 5,776 | 1.13 % | 4.3 % | 0.41 % | 91 % | 0 | 4.5 % |
| `clock_move` | 111 | 0 | 111 of 111 | 0 | 0 | 8,042 of 8,042 | 0.49 % | 1.2 % | 0.53 % | 98 % | 0 | 0.0 % |
| `swap_in_second` | 111 | 0 | 111 of 111 | 0 | 0 | 513 of 513 | 0.00 % | 1.3 % | 0.00 % | 89 % | 0 | 0.0 % |
| `foul_changes_team` | 108 | 3 | 108 of 108 | 0 | 0 | 30,700 of 30,700 | 1.44 % | 2.7 % | 1.65 % | 98 % | 0 | 7.4 % |

| Table | Share of its rows changed, median | Largest |
|---|---:|---:|
| `chances` | 0.63 % | 3.5 % |
| `events` | 0.22 % | 99.3 % |
| `lineup_stints` | 0.00 % | 45.2 % |
| `player_game_pbp` | 5.26 % | 11.8 % |
| `possessions` | 1.43 % | 100.0 % |
| `state_segments` | 0.64 % | 3.8 % |
| `state_transitions` | 0.59 % | 9.8 % |
| `team_game_pbp` | 50.00 % | 100.0 % |

A cumulative column spreads a change: the running score of the source sits on every later event row, and the score at the start sits on every later possession row (resolution C11).

### 7.7 Acceptance

| Acceptance row | Metric | Scope | Threshold | Status | Measured, or why not | Results | On fail |
|---|---|---|---|---|---|---|---|
| ACC-DP-PV-1 | the same file registered twice: pulls, versions, new partitions; held pulls with stored headers | every held game | 2 pulls, 1 version, 0 new partitions; pulls without headers counted | met | 37 of 37 games: 2 pulls, 1 version, 0 new partitions. 35 held pulls have their headers stored, 2 were saved without (counted). The ETag equals length and sha1 of the body on 35 of 35 | `results/platform_test/pbp_versions.json#versions` | version rule defect |
| ACC-DP-PV-2 | synthetic corrections whose diff equals the edit made; duplicate source play ids per pull | every trial of ALG-PV-6; every held pull | all trials; duplicates counted (0 expected) | met | 913 of 913 diffs equal the edit made (876 corrections and 37 controls); 0 duplicate source play ids in 17,798 rows of 37 pulls | `results/platform_test/pbp_versions.json#diff` | diff defect, or the match key is not unique (OQ-DP-PV-1) |
| ACC-DP-PV-3 | trials where the incremental result equals the clean full build (content hash and file hash of every table); trials where old + change set = new | every trial of ALG-PV-6 | all and all | met | 876 of 876 trials equal the clean full build: 7,884 files compared, 0 unequal, 1,809 of them not rebuilt by the incremental run. Old output + change set = new output in 876 of 876. The game gate of item 1 on the corrected versions: 648 stay served; 216 fail it as broken_score (every trial of the two score kinds on a two-sided game: the synthetic edit moves the running score and not the game record) and 12 are trials on P03, which failed the gate before. For those 228 the equality proves the mechanism, not a served result; with the final score a pull of the game record would give, all 216 pass again | `results/platform_test/pbp_versions.json#equality` | an undeclared dependency or a writer that is not deterministic |
| ACC-DP-PV-4 | change-set rows that end before the earliest changed instant; dimensions changed outside the prediction | every trial | 0; 0 (the shares of rows changed and rewritten are reported beside them; a report is no threshold) | met | 0 change-set rows end before the earliest changed instant; 0 trials change a dimension outside the prediction. Share of the game's derived rows that changed (the size of the change set): median 1.08 %, quartiles 0.20 % and 2.63 %, largest 22.0 %; per kind in the results file; median 0.63 % over the 648 versions that stay served and 10.9 % over the 228 the gate withdraws. Share of the derived rows rewritten (the compute): median 98.1 %, smallest 88.1 %; 3,095 stages run where clean builds run 4,380. 253 of 876 trials change rows that start after the changed clock range | `results/platform_test/pbp_versions.json#reach` | the fold is not causal, or field_classes is wrong |
| ACC-DP-PV-5 | old partitions whose file hash changed | every trial | 0 | met | 0 of 9,636 old files changed over 876 trials (raw bodies and content partitions); 0 raw bodies fail their stored hash | `results/platform_test/pbp_versions.json#old_version` | something overwrote a version (rule X-3) |
| ACC-DP-PV-6 | as-of sessions before the correction whose snapshot id or first_bindings values differ after the correction was ingested | every trial | 0 | met | 0 of 1,752 sessions opened as of a time before the correction differ in snapshot id or in any of the 44 bound metric values; 876 of 876 sessions opened at the correction see the new version | `results/platform_test/pbp_versions.json#as_of_known` | the past changed - session or pointer defect |
| ACC-DP-PV-7 | inserted and changed rows that do not resolve to the new pull; retracted rows still current | every trial | 0 and 0 | met | 0 of 195,527 inserted, changed and renumbered rows fail to resolve to play rows of the new version and to the new pull; 0 retracted rows still current. The longest chain has 6 hops from the changed row to the raw pull, in the unit of rule X-18 (a player box row, its stint, the segment, the transition, the event, the play row, the pull). Until 0.1.1 this row said 4: counted to the play rows, with a stint walked straight to its transitions. 6 is over the bound of R-DQ-04, which ACC-DP-LN-10 reports as failed; no threshold of this row is a hop count | `results/platform_test/pbp_versions.json#lineage` | lineage or pointer defect |
| ACC-DP-PV-8 | real re-pulls: games with a pull in each due slot; real diffs by class | processed games after their slots | every due slot filled; every real diff stored | not yet testable | No game was pulled twice from the per-game endpoint and this baseline makes no network call (OQ-DP-PV-1). The only overlap held (5,368 shooting rows through two endpoints, one to two days apart) shows 0 rows differing. | - | schedule defect |
| ACC-DP-PV-9 | stat_corrections rows against the served answers that differ between the session before and the session after a correction; the rows the stage writes against a clean build of the corrected file; rows for a cosmetic change | one correction on each held game, every bound id and variant at the game grains, asked through the entry point; every trial for the re-score mechanism | equal sets; equal sets; 0 | **failed** | Against what is served (37 games, one correction each, 70 ids): 4,546 served answers changed on 3,748 keys. 418 moved; 4,128 were withdrawn, because 10 corrected versions fail the gate as broken_score and every fold-derived value of those games goes. The 486 stored rows hold 163 of the 3,748 keys, miss 3,585 and hold 323 keys whose served value did not change (the official box is served first). Equal in 9 of 37 games. The mechanism alone, on 44 stand-in expressions over the fold's box rows: the rows equal the values that differ against a clean build in 876 of 876 trials (11,421 rows; 11,753 of 144,912 values recomputed; 6,527 of the rows in trials whose version the gate withdraws); 0 rows in 37 cosmetic control trials<br>The first threshold is missed. The stage scores stand-in expressions over the fold's box rows. It knows nothing of the official box, the game gate, variants, or the 26 bound ids it has no expression for, so it writes rows for values no product saw move and misses values that moved or were withdrawn. Until 0.1.1 the row was marked met on the stand-in check alone, and that check took its newer values from the lake the incremental run had written. What exists now: the reference of what the table must hold (query_layer.served_corrections, tested) and the measurement. What is missing: the stage that writes it, with the gate result and the official box among its declared inputs (follow-up FU-2, OQ-DP-PV-9). | `results/platform_test/query_layer.json#sessions.stat_corrections_against_served_values` | re-score defect |
| ACC-DP-PV-10 | official box: pulls stored as versions, box diffs logged with old and new value; dependent outputs re-run within rerun_within_days of a changed version | processed games after their box pulls; every changed version | 100 % of box diffs logged; every dependent output re-run within rerun_within_days (the test of the live R-SY-20) | not yet testable | No official box was pulled twice and no schedule runs under the build freeze. The box side of R-SY-20 is carried over from the live row and not designed in this pack: no box version table, no box diff, no prototype (OQ-DP-PV-8). Stated here so that the two clauses are not lost. | - | schedule or box-diff defect |

### 7.8 The prototype

- **Tool:** `tools/specgen/platform/pbp_versions.py`. **Results:** `results/platform_test/pbp_versions.json`. Status: run.
- **Run again:** `python tools/specgen/platform/pbp_versions.py --check` runs the prototype on the private data and compares with the results file (times left out).
- **Private outputs:** One lake per game in the layout of cross_item.layout under the private scratch of label ev-pbp_versions (raw pull, catalogue, 9 content partitions, pointer logs, run records); the trial lakes B and C are deleted after their checks; per-trial records in runs/trials.jsonl.

What the prototype proved:

- All four checks hold in 876 of 876 synthetic corrections (37 games, 8 kinds, 3 trials each; 12 trials had no eligible row, all in P03). (a) The incremental result is the clean full build of the corrected file, file for file: 7,884 Parquet files compared, 0 unequal. (b) 0 changed rows end before the earliest changed instant. (c) 0 of 9,636 old files changed; 0 of 1,752 sessions as of a time before the correction differ. (d) 195,527 changed rows resolve to play rows of the new version and to the new pull, in at most 6 hops from the row to the raw pull (rule X-18).
- What the four checks do not say (review loop 1): that a corrected version is served. The game gate of item 1 withdraws 216 of the 876 (the two score kinds end as broken_score, because the edit moves the running score and not the game record); 648 stay served and 12 are trials on the game that failed the gate before. With the final score a pull of the game record would give, the 216 pass.
- Share of the game's derived rows that changed (inserted, retracted or changed: the size of the change set, not the compute; 8 tables, 125,343 rows in 37 games), median and largest per kind: two_to_three 10.74 % (21.4 %); remove_made_shot 11.36 % (22.0 %); insert_turnover 1.10 % (1.4 %); recredit_rebound 0.09 % (0.1 %); insert_substitution 1.13 % (4.3 %); clock_move 0.49 % (1.2 %); swap_in_second 0.00 % (1.3 %); foul_changes_team 1.44 % (2.7 %). Over all trials: median 1.08 %, largest 22.0 %. Below the events table the medians are: two_to_three 4.09 %; remove_made_shot 5.01 %; insert_turnover 1.26 %; recredit_rebound 0.07 %; insert_substitution 0.41 %; clock_move 0.53 %; swap_in_second 0.00 %; foul_changes_team 1.65 %. The compute is another number: a stage that runs writes its whole partition, so a median of 98.1 % of a game's derived rows is rewritten (88.7 % for a swap inside a second, 98.4 % for a score fix).
- Skipping by declared slice works and is provable: the incremental runs executed 3,095 stages where clean builds executed 4,380; the 1,809 table files that were not rebuilt are byte-equal to the clean build. A re-credited rebound never re-runs possessions or lineup stints; a clock fix never re-runs lineup stints and re-runs the box in 12 of 111; a swap inside a second re-runs the box in 15 of 111.
- The clock-range rule of R-SY-20 is false as written: 253 of 876 trials change rows that start after the latest changed instant (inserted turnover 104 of 108, foul to the other team 106 of 108), and 367 of 876 change a state row that lasts to the last transition. The causality half holds without exception.
- Ordinals do not spread a change when they are kept out of ids and read as marks: after an inserted turnover 79 of 108 trials renumber rows to the end of the game and 7 change one there. Cumulative columns do spread it: a 1-point fix changes a median of 49 % of the possession rows (score at the start of the possession) and 50 % of the event rows (the source writes the running score on every later row), against 1.1 % of the segment rows.
- Versions: the same file twice is 2 pulls, 1 version and 0 new partitions in 37 of 37 games; 913 of 913 corrected files are a new version; a reverted correction returns to the old version id, the old snapshot id and 0 new content partitions in 37 of 37. A cosmetic change is a new version with the same fold input: 0 stages run, 0 rows change (37 of 37).
- Diff on the source's own play id: 913 of 913 diffs report exactly the edit made (rows added, removed, moved; changed fields per row) and nothing else. The play id is unique in every held pull (17,798 rows, 0 duplicates) and starts with the game id in 37 of 37; the surrogate row id is in play-id order in 2 of 37 pulls. The re-key pass is exercised on hand-built rows only: no real re-keyed play is held.
- Re-scoring by moved column is exact: the stat_corrections rows equal the values that differ between two full computations in 876 of 876 trials. 11,753 of 144,912 values were recomputed (8.1 %) and 11,421 of those changed; 3,876 corrections are shown as published by view v_stat_correction, as expected (the flag is no longer stored in the partition). Scored with 44 stand-in bindings over the fold-derived box rows, not with the SQL bindings of the query layer: this proves the mechanism only. Against what the query layer serves the rows do not hold (ACC-DP-PV-9, failed): on one correction per game they miss 3,585 of 3,748 served keys that changed and hold 323 that did not.
- The fold stays well-formed under every correction: 0 of 876 corrected games have an untyped transition, a segment break or a view cell that differs. The pipeline of this prototype reproduces the fold of item 1 on the stored events in 37 of 37 games and its possessions in 37 of 37; box points equal the final score in 36 of 37 (not in P03).
- Found on the way: an id from the trigger row is not stable when one transition is written for a group of rows - a swap of two substitution rows inside a second retracts and inserts the same lineup transition under a new id in 12 of 111 swaps (proposal PP-PV-3). The incremental run takes longer than a clean build at this tier (median 0.42 s against 0.33 s): the skip saves less than the diff, the change set and the re-score cost; its worth here is the proof of what is untouched.
- Not proved: anything about a real correction. No game is held in two pulls (ACC-DP-PV-8, OQ-DP-PV-1): whether the play id survives a re-ingest, what a real diff looks like, whether the source answers "not modified". The tamper test and the 1 % lineage sample belong to item 3; the stages after the fold and the metric bindings here are stand-ins for the code of items 2 and 3 and check (a) says nothing about that code.

### 7.9 Proposals this item wrote against other files

| Proposal | Against | Change | Why, or the fault | Evidence | What the integration did with it |
|---|---|---|---|---|---|
| PP-PV-1 | cross_item.ids (pbp_version_id carried by events) and the events row of lineage.schemas | events carries no pbp_version_id column. The link is the partition manifest (input slice = fold_input_sha256) and the fold_input_sha256 column of pbp_versions. | A cosmetic change makes a new version and re-runs nothing below the parse; a version id in the event rows would make the stored events differ from a clean build of the new version. | measured: 37 of 37 cosmetic control trials - new version, 0 stages run, events file equal to the clean build (results/platform_test/pbp_versions.json, key stat_corrections) | applied: cross_item.ids.pbp_version_id is no longer carried by events and the column is out of the change set |
| PP-PV-2 | the state_transitions row of lineage.schemas (supersedes_id) and schema/tables | No supersedes column in the content partition of a re-pull correction; the change-set row is the link (ALG-PV-4 step 6). | A clean build has no old version to name; the column breaks rule X-1 and check (a). | measured: 7,884 of 7,884 files equal to the clean build without the column (results/platform_test/pbp_versions.json, key equality) | applied: column_redefinitions of the change set (state_transitions.supersedes_id) |
| PP-PV-3 | cross_item.ids.transition_id and the K09 harness (one T22 per instant, written at its last substitution row) | A transition written for a group of rows takes the smallest play id of the group as its trigger, not the last row in file order. | Two substitution rows that swap inside a second change no state, yet the lineup transition, its segments and its stints come back under new ids. | measured: 12 of 111 swaps inside a second and 14 of 876 trials in all retract and insert a transition of equal content (results/platform_test/pbp_versions.json, key reach) | in_change_set: harness_proposals HP-9 (not applied; with OQ-DP-TN-5) |
| PP-PV-4 | schema/platform_changes.yaml, new table pbp_versions | Two more catalogue columns: n_rows_out_of_clock_order and the list of leaf fields without a class. | ALG-PV-1 step 7 counts both; a pull with either needs a look before it is folded. | measured: 0 and 0 in the 37 held pulls (results/platform_test/pbp_versions.json, key versions) | applied: the two columns are in table pbp_versions of the change set |
| PP-PV-5 | the possession table of the query layer (item 2) | Decide whether the score at the start of a possession is stored or served by the view. Stored, a 1-point fix changes every later possession row; a stage that does not read it must declare a slice without it. | It is the largest single source of changed rows below the events table. | measured: a made 2 to 3 changes a median of 49 % of the possession rows and 0.6 % of the chance rows, which carry no running score (results/platform_test/pbp_versions.json, key per_kind.two_to_three) | decided: stored, as a carried column, in the home / away form: the two scores at the start (cross_item.resolutions C11; other_renames and column_redefinitions of possessions.margin_start in the change set) |
| PP-PV-6 | tools/specgen/platform/dplib.py (scratch_dir) | Allow the hyphen of the labels the lead hands out, or name the labels without one. | Both prototypes so far build their scratch path by hand. | definition: the label of this item is ev-pbp_versions | applied: dplib.scratch_dir takes a hyphen |

## 8. What is measured and what is assumed

Every parameter carries a why and an evidence tag. Of 41 parameters:

| Evidence tag | Parameters | Means |
|---|---:|---|
| `measured` | 17 | on our own data; names the result file (a research number of 11 Nov names the private research file and the prototype result that will replace it) |
| `requirement` | 8 | a live-requirement id |
| `definition` | 5 | true by construction (a rule of this pack, an identity) |
| `assumed` | 5 | not measured; says why this value and which measurement will replace it |
| `published` | 3 | an outside source with a citation |
| `decision` | 2 | a recorded decision (K01-K29, D01-D45, an owner answer) |
| `config` | 1 | mirrors a value of another config file of the repo |

The 5 assumed parameters, each with the measurement that will replace it:

| Parameter | Item | Value | Unit | Why assumed, and what replaces it |
|---|---|---|---|---|
| `lineup_resync_instants` | Team-neutral storage | 3 | instants | assumed: not measured. The four held games with a stretch of differences have stretches of 1, 11, 16 and 21 instants (results/platform_test/team_neutral.json#breaks.kinds), so 3 would re-sync three of them. Set by a test when HP-6 is built. |
| `lineage_overhead_cap_share` | Row lineage | 0.2 | share of partition bytes | assumed: not derived from a measurement; measured since: results/platform_test/lineage.json#overhead - 22.4 % without run records, 28.8 % with them, 17 bytes per row |
| `tamper_trials` | Row lineage | 5 | trials of each kind | assumed: enough to show the rule on different games; cheap to raise |
| `run_time_tolerance_share` | Row lineage | 0.1 | share of wall time | assumed: a tenth, as the row was first written; measured: results/platform_test/lineage.json#run_records - 89 to 93 % of the first build sits inside run records over five runs |
| `rekey_clock_tol_s` | Play-by-play corrections | 5 | s | assumed: no real re-ingest is held; set from the first real diff that shows a removed and added pair (OQ-DP-PV-1) |

**What the numbers rest on.**

- 37 held games, all with the focus programme on one side. Every game has two teams, so home and away are both tested; a game between two other teams is not held.
- 876 corrections, all synthetic: made by editing a held pull. No game is held in two real pulls.
- SQLite 3.43 through a shim (pyarrow reads the Parquet files). DuckDB is not installed. The shim loads a base view from its files, writes \$name as :name and runs a table macro as its body; the SQL text is the repo's.
- The play-by-play tier only: no frame table and no second table exists, so nothing is measured about them (storage share, class `partition`).
- Wall times are from one laptop shared with other runs; they are reported and not compared by `--check`.

**What is not proven**, row by row:

- ACC-DP-TN-4 (failed): The two score parts hold. The possession part does not: in 12 of 36 games one side has 2 or 3 possessions more than the other in a half. The fold gives one side two possessions in a row 53 times in 4,928 (POS-02): 42 times through typing faults of ours at free-throw trips and at the start of a period (SP-4, SP-5, SP-6), 11 times through a change of control the pull has no row for. Each of the 12 games carries one more counted break; none is blocked. Expected to hold after SP-4 to SP-6; to be shown by a new run.
- ACC-DP-TN-9 (not yet testable): We hold no game between two other teams and this baseline makes no network call (OQ-DP-TN-1). Name-blindness and the mirror test are the evidence until then. Two couplings to the focus programme are stated, not hidden. One is data: one team id is in all 37 held games, and the two games-list files hold that team's schedule only. One was code and is removed in 0.1.1: the loader found a game record only in a file whose name carries the programme (\*\_games_msu\*), so the first game of two other teams would have stopped item 1 and, through it, items 2 to 4. The loader now reads any games file and finds the record by game id; a game without a record gets pbp_status missing_record. Tested with the record file renamed (tests/platform/test_team_neutral.py).
- ACC-DP-QL-11 (not yet testable): DuckDB is not installed in the test environment (import fails, 20 Nov). The SQL text is run by SQLite through the shim and is checked to stay inside the dialect both share. The script DuckDB would run for a session is written by query_layer.py --emit-duckdb and has never been executed; OQ-DP-QL-1.
- ACC-DP-LN-9 (failed): The cap of 20 % is missed. A play-by-play-tier row is about 60 bytes on disk and a key is a 16-character hash that does not compress, so a share is a hard measure here: the same 17 bytes would be under 1 % of a frame row. The largest single column is the 64-character row hash of the play rows (7.4 % of all partition bytes). Storing it at 16 characters would bring the total to about 23 %. Not hidden and not re-scoped: OQ-DP-LN-4.
- ACC-DP-LN-10 (failed): R-DQ-04 says 5. The stage graph is 7 stages deep (raw file, play rows, events, fold, lineup stints, box rows, change sets), so a table written about the box tables is 6 manifest hops from a pull, and a row chain is longer again because a segment reaches its event through its transition. The bound holds for every table a snapshot binds. It cannot hold for the rest without dropping a stage. OQ-DP-LN-3.
- ACC-DP-PV-8 (not yet testable): No game was pulled twice from the per-game endpoint and this baseline makes no network call (OQ-DP-PV-1). The only overlap held (5,368 shooting rows through two endpoints, one to two days apart) shows 0 rows differing.
- ACC-DP-PV-9 (failed): The first threshold is missed. The stage scores stand-in expressions over the fold's box rows. It knows nothing of the official box, the game gate, variants, or the 26 bound ids it has no expression for, so it writes rows for values no product saw move and misses values that moved or were withdrawn. Until 0.1.1 the row was marked met on the stand-in check alone, and that check took its newer values from the lake the incremental run had written. What exists now: the reference of what the table must hold (query_layer.served_corrections, tested) and the measurement. What is missing: the stage that writes it, with the gate result and the official box among its declared inputs (follow-up FU-2, OQ-DP-PV-9).
- ACC-DP-PV-10 (not yet testable): No official box was pulled twice and no schedule runs under the build freeze. The box side of R-SY-20 is carried over from the live row and not designed in this pack: no box version table, no box diff, no prototype (OQ-DP-PV-8). Stated here so that the two clauses are not lost.
- Lineage: Nothing about frame or second tables (class partition): none is built.
- Lineage: The hop bound of R-DQ-04 holds for the tables of a snapshot only (ACC-DP-LN-10, failed).
- Lineage: The brute-force list covers the range and rule stages. The fold itself (class key) is not checked this way: one fold takes 0.1 s and a game has about 480 input rows.
- Lineage: The code walk follows names; a file read through a path built at run time would escape it.
- Corrections: The stages after the fold and the metric bindings are minimal derivations of this prototype (stand-ins for items 2 and 3). The session checks on the SQL of item 2 hold on 37 games with one correction each (ACC-DP-QL-7), and the pipeline of item 3 runs them on 37 games. The stat corrections do not hold against what the query layer serves (ACC-DP-PV-9, failed): follow-up FU-2 makes them a stage of the query layer.
- The gate caps: the three caps of the game gate were set after seeing the 37 held games; no held game tests one from above (OQ-DP-TN-7).

## 9. Open questions for Aldemir

32 questions. Each has a recommended answer; an unanswered question does not block the other baselines. The first 4 are about the baseline as a whole.

**All four items**

| Id | Question | Recommended answer | Status |
|---|---|---|---|
| OQ-DP-X-1 | Older public pages carry real game ids and team names (results/state_machine_test/README.md, the fixture path of R-DQ-12). Recode them to game codes? | Leave the two pilot pages (two public broadcasts, already published), use codes for everything new, and change the fixture path of R-DQ-12 to a code. | Open - needs Aldemir. |
| OQ-DP-X-2 | Three open questions ask for calls on the licensed source (OQ-DP-TN-1: games between other teams; OQ-DP-PV-1: a first real re-pull; OQ-DP-PV-5: the game record with every play-by-play pull). Approve them as one batch? | Yes, one batch after this baseline is committed: 10 games between other teams (10 play-by-play calls and at most 10 game-record calls), 8 games pulled again with their game records (16 calls) and one conditional request, 37 calls at most. It makes two of the three rows testable that are not yet (ACC-DP-TN-9, ACC-DP-PV-8); the third needs DuckDB. | Open - needs Aldemir (network calls on a licensed source; none was made in this baseline). |
| OQ-DP-X-4 | The live R-EN-25 fixes the first build at the 43 + 4 tables of D04. This change set proposes 15 new tables; three are on that list by name (pbp_versions, stat_corrections, stage_outputs) and twelve are not (pbp_plays, pbp_version_pulls, pbp_diffs, change_sets, stage_runs, current_pointers, game_gate_results, team_game_pbp, player_game_pbp, metric_value_log, snapshots, version_documents). Do the twelve join the first build? | Yes for the nine a Priority row cannot work without (pbp_plays, pbp_version_pulls, pbp_diffs, change_sets, stage_runs, current_pointers, game_gate_results, metric_value_log, snapshots); the box tables from play-by-play and version_documents when their first consumer is built. Each table names the row that needs it (resolution C16). | Open - needs Aldemir (added by review loop 1, 2 Dec; R-EN-25 was not in the revision this pack was first written against). |
| OQ-DP-X-3 | Four acceptance rows are failed and stay failed in 0.1.1: possession balance (ACC-DP-TN-4), storage cost of lineage (ACC-DP-LN-9), hop bound (ACC-DP-LN-10) and, since review loop 1, stat corrections against what is served (ACC-DP-PV-9). Is baseline 6 accepted with them open, each tied to a decision of yours? | Yes for the first three: the first is a typing fault of the state machine with proposals ready (OQ-DP-TN-5), the other two are thresholds written before anything was measured (OQ-DP-LN-4, OQ-DP-LN-3). The fourth is a fault of this baseline, found by its review: the table is filled from stand-in expressions and is not what the query layer serves. Accept it as failed and visible, with follow-up FU-2 first in line (OQ-DP-PV-9); nothing downstream reads the table yet. | Open - needs Aldemir. |

**Team-neutral storage**

| Id | Question | Recommended answer | Status |
|---|---|---|---|
| OQ-DP-TN-1 | The literal test of R-MD-35 needs a game the focus programme does not play. We hold none. May we pull some? | Yes, after this baseline: 10 games between other teams from 5 conferences, with 1 overtime game and 1 neutral-site game (10 play-by-play calls and at most 10 game-record calls on the licensed source). | Open - needs Aldemir (network calls on a licensed source). |
| OQ-DP-TN-2 | At a neutral site, which source's home listing is the source of record when sources disagree? | The ESPN listing (R-FD-02 makes the ESPN game id the game key), written to games.home_away_source. | Open - a one-line answer. |
| OQ-DP-TN-3 | The game with one team on every row (P03): quarantine it or repair it by hand? | Quarantine (pbp_status = broken_attribution), keep it as the test case of the gate, and pull it again once (with OQ-DP-PV-1) to see whether the source has fixed it. | Open. |
| OQ-DP-TN-4 | A typing fault of ours (a foul and its free throws on two clock readings, a second-half possession taken from the arrow) sits in 33 of 36 games. Does such a game stay out of every product until the fault is fixed, or does the fault count like a gap of the source? | Count it like a gap, under one cap, with its class kept (done in 0.1.0). Blocking leaves 3 games. The machine gate still blocks at one break. | Open - needs Aldemir. The prototype follows the recommended answer before it is given; ACC-DP-TN-7 says so. |
| OQ-DP-TN-5 | May the nine proposals (SP-4 to SP-8, HP-5 to HP-8) be applied to config/state_machine.yaml and to the K09 harness during the freeze, with the 37 games folded again? | Yes: both files are spec and evidence, not src/. Order SP-5, HP-5, SP-4, HP-6, SP-6, then the rest. Tried on the input rows, three of them already take the breaks without lineup from 396 to 216. | Open - needs Aldemir (it reopens baseline 2 for nine changes). |
| OQ-DP-TN-7 | Three caps of the game gate were set after seeing the 37 held games: counted breaks 50 (largest held 31), lineup breaks 60 (largest two-sided 24), clock gap 120 s (largest held 43 s). No held game tests any of them from above. Keep them as provisional caps? | Yes, as provisional and marked fitted (done). Replace each by the 99th percentile over at least 200 games, with the games of other teams of OQ-DP-TN-1 among them. Until then the proof that the gate rejects is the made-up failing games of the tests, not the held games. | Open - needs Aldemir (added by review loop 1, 2 Dec). |
| OQ-DP-TN-6 | One game counts two team timeouts more than the budget the harness holds. Is the budget rule short, or is a row credited to the wrong side? | Read the two rows against the official box score and the rules book (timeouts in the last minute, media timeouts taken over by a team timeout) when the foundation audit of baseline 2 is fixed. Until then the kind stays a source gap with low confidence. | Open - a reading task, no decision needed. |

**One SQL query layer by metric id**

| Id | Question | Recommended answer | Status |
|---|---|---|---|
| OQ-DP-QL-1 | DuckDB is not in the test environment. Install it (one wheel, no server), or keep proving the SQL through the shim? | Install it. R-EN-18 names DuckDB. The shim proves the numbers and that the text is valid SQL; it cannot prove that DuckDB reads the same text the same way (typed parameters, table macros, read_parquet). The session script is ready to run. | Open - needs the lead's or Aldemir's yes (a new package). |
| OQ-DP-QL-2 | The registry's level field is free text (60 different leading tokens) and its count block says 399 computable-now metrics in one place and 402 in another. Who maps level to the eleven grains? | The pack maps the 93 box and play-by-play metrics the L4 reproduction checked (70 are bound now); the registry owner adds a grain field for the rest and fixes the count block (402 by counting entries). | Open. |
| OQ-DP-QL-3 | We hold a player box for one programme only. Is player grain for the other team in scope now? | No new pull now. Player grain for the other team is served from the fold today (384 rows, minutes null where the lineups failed the gate) and says so on the answer; list the other teams' player-box pull as a later call. | Open. |
| OQ-DP-QL-4 | Fourteen bound registry ids hold more than one value (wins, losses and share won under one id; two forms of the free-throw factor). Split them in the registry, or keep variants in the binding? | Keep variants now. Ask the registry owner to declare the values of an id as a list, so the default is a registry decision and not the order of a binding file. | Open - registry owner. |
| OQ-DP-QL-5 | The registry default of true shooting uses a free-throw coefficient of 0.475; the publisher, and so every number a coach sees elsewhere, uses 0.44 (69 of 70 team rows differ by default, up to 1.2 points). Which is the default a view shows? | Keep the registry default in the layer and let a view of the views catalogue name the parameter when it shows a number next to the publisher's. Decide per view in baseline 5, not per metric here. | Open - needs Aldemir. |
| OQ-DP-QL-6 | From play-by-play alone, assists differ from the official box in 23 of 68 team rows (largest 3) and fouls in 1. May assists, and what is built on them (assist to turnover, game score), be served from the fold as if official? | Serve them, with the box source on the answer (done) and a mark "from play-by-play" in any view that shows them for a team without an official box. Do not hide them: for a game we hold no box for, they are the only number. | Open - needs Aldemir. |
| OQ-DP-QL-7 | Possessions: the registry counts them with the fold; the publisher stores its own count. Offensive rating, turnover percentage and pace differ from the publisher in 49 to 59 of 68 team rows by default. Is the fold's count the default while item 1 reports possession breaks in 12 of 36 games? | Yes, keep the registry's rule as the default and serve the publisher's count as a variant (done). Revisit after the typing proposals of item 1 are applied; until then a view should show which count it uses. | Open - depends on OQ-DP-TN-5. |

**Row lineage**

| Id | Question | Recommended answer | Status |
|---|---|---|---|
| OQ-DP-LN-1 | schema/tables/run_records.yaml is one row per runner run. Keep it next to the new stage_runs, or replace it? | Keep both: run_records is the run of the whole pipeline (R-RR-01, with its requirement results); stage_runs is one row per stage execution and points to it. | Closed on 2 Dec 2026: keep both. The repo already answers it: the views catalogue reads run_records (GPU hours, storage) and stage_runs side by side (config/views/views_studio.yaml), and the live-state change set adds a column to run_records (schema/live_state_changes.yaml). What stays to do is not ours: the inspector of the views catalogue declares only run_records as its lineage input and cannot resolve one row or one served value from it; it should read v_lineage, stage_outputs.inputs and metric_value_log.lineage_handle (follow-up FU-12, views owner). |
| OQ-DP-LN-2 | Money cost per stage: which rates? | The cost model of R-CS-13 owns the rates. Until it exists cost_usd is 0 for the play-by-play tier (no GPU, no external call after the pull) and the fields stay in the record. | Open. |
| OQ-DP-LN-3 | R-DQ-04 bounds the manifest chain at 5 hops. Measured: 5 for every table of a snapshot, 6 for change sets and stat corrections, and row chains of up to 8. Which bound? | Keep 5 for the manifest chain of the tables a snapshot binds (met). Allow one more for a table written about them (change sets, stat corrections). Bound a row chain by the depth of the stage graph, checked by the lint, not by a number in a requirement. | Open. ACC-DP-LN-10 stays failed until decided. |
| OQ-DP-LN-4 | The cost of lineage is 17 bytes per row, 28.8 % of the partition bytes at the play-by-play tier, over the planned 20 %. Change the measure, the cap or the columns? | State the cap in bytes per row for tables of class key, range and rule, and keep a share only for class partition (frame and second tables). Shorten the row hash of the play rows to 16 characters (PP-LN-10). No number is needed before the first frame table exists. | Open. ACC-DP-LN-9 stays failed until decided. |
| OQ-DP-LN-5 | Every run of this baseline came from code files that are in no commit (1,542 of 1,542 run records). May evidence runs stay that way during the freeze? | Yes during the freeze, recorded as now. Commit baseline 6 before its numbers are cited elsewhere, and let the production runner refuse a declared file that is not at a commit. | Open. |

**Play-by-play corrections**

| Id | Question | Recommended answer | Status |
|---|---|---|---|
| OQ-DP-PV-1 | We hold no real revision of any game. May we pull again the two games of the new season and a sample of last season, and try one conditional request to see whether the source answers "not modified" and whether that costs a call? | Yes: the two new-season games (past 8 days), five older games and the one-sided game P03; one conditional request. 9 calls. It gives the first real diff, tests the match key and settles the ETag question. | Open - needs Aldemir (network calls on a licensed source). |
| OQ-DP-PV-2 | The one-week window comes from a 2005 summary of the NCAA statistics policy. Is it still the rule? | Read the current NCAA statisticians' manual before the schedule is called a rule; until then repull_offsets_days is a proposal. | Open - a reading task, no data call. |
| OQ-DP-PV-3 | The row of R-SY-20 says "re-scored only where the changed clock range overlaps". The measurement says that rule is false for counting state. Reword it? | Yes, as in schema/platform_changes.yaml requirement_text_fixes: rows that differ from a full rebuild, nothing before the earliest change, re-run by declared inputs. | Open - needs Aldemir (a change to a Priority requirement). Measured again on 20 Nov: 253 of 876 synthetic corrections change rows that start after the changed clock range; 0 change a row that ends before it. |
| OQ-DP-PV-4 | Two of the held pulls were saved without response headers (the pull script changed between 19 Oct and 7 Nov). One writer for every pull? | Yes: every pull goes through one raw-store writer in the house style of the markets collector; ad-hoc scripts stop. Nothing to build during the freeze; the rule is R-SY-12 above. | Open. |
| OQ-DP-PV-5 | A score correction in the play-by-play leaves the game record (final score) as it was until that is pulled again; the fold then reports one break (final score differs). Pull the game record in the same slot as the play-by-play? | Yes: one more call per slot (6 per game instead of 3). A correction that moves the score is then one consistent pair of versions, and the gate of item 1 does not flag a corrected game as broken_score. | Open - needs Aldemir (call budget). Measured on 2 Dec (results/platform_test/pbp_versions.json, key gate): the gate of item 1 on each corrected version. Every trial of the two score kinds ends as broken_score with the game row as it is, and passes again with the final score a pull of the game record would give. Until this is answered, a real score correction withdraws the game from every product instead of correcting its values. |
| OQ-DP-PV-6 | A stat correction marks a value as shown when a product logged it. Which products log (every dashboard view, or only stored reports and anything sent to staff)? | Stored reports, exports and anything sent outside the session log their values; an interactive view logs nothing and shows the snapshot id instead. Decide with the views catalogue (baseline 5). | Open. |
| OQ-DP-PV-8 | The live R-SY-20 also covers the official box: pulled again weekly, versioned, box diffs logged with old and new value, dependent outputs re-run within 7 days. This pack carries the clauses over and designs none of them. Who designs the box side, and where do box diffs land? | Design it with the first real re-pull batch (OQ-DP-X-2): the box files go through the same raw store and version rule as play-by-play (a pull, a content hash, a version); a diff of two box versions is a table of its own (box_diffs: game, team, player, stat, old, new); a changed stat that a registry id serves becomes a stat_corrections row. Until then ACC-DP-PV-10 stays not yet testable and says so. | Open - needs Aldemir (added by review loop 1, 2 Dec). |
| OQ-DP-PV-9 | stat_corrections does not hold what the query layer serves: the stage scores stand-in expressions over the fold's box rows. Measured on one correction per game, it misses served values that moved and writes rows for values that did not (ACC-DP-PV-9, failed). Rebuild the stage on the entry point now, or accept the baseline with this row failed? | Accept the baseline with the row failed and do follow-up FU-2 first when the freeze lifts: make stat_corrections a stage of the query layer that reads the two snapshots and writes query_layer.served_corrections, with the gate result and the official box among its declared inputs. The reference diff and its tests are in the repo; what is missing is the stage, its place in the stage graph and its lineage rule. | Open - needs Aldemir (added by review loop 1, 2 Dec). |
| OQ-DP-PV-7 | The one-sided game P03 gives no eligible row for four of the eight correction kinds. Count it in the corrections test at all? | Keep it: the four kinds that can run on it pass, and the 12 skipped trials are reported as not applicable, never as passed. | Open - a reporting choice. |

**Calls on outside sources this baseline would want.** None was made: this baseline made no network call. The questions that ask for one:

| Id | What would be pulled |
|---|---|
| OQ-DP-X-2 | Yes, one batch after this baseline is committed: 10 games between other teams (10 play-by-play calls and at most 10 game-record calls), 8 games pulled again with their game records (16 calls) and one conditional request, 37 calls at most. It makes two of the three rows testable that are not yet (ACC-DP-TN-9, ACC-DP-PV-8); the third needs DuckDB. |
| OQ-DP-TN-1 | Yes, after this baseline: 10 games between other teams from 5 conferences, with 1 overtime game and 1 neutral-site game (10 play-by-play calls and at most 10 game-record calls on the licensed source). |
| OQ-DP-QL-3 | No new pull now. Player grain for the other team is served from the fold today (384 rows, minutes null where the lineups failed the gate) and says so on the answer; list the other teams' player-box pull as a later call. |
| OQ-DP-PV-1 | Yes: the two new-season games (past 8 days), five older games and the one-sided game P03; one conditional request. 9 calls. It gives the first real diff, tests the match key and settles the ETag question. |
| OQ-DP-PV-5 | Yes: one more call per slot (6 per game instead of 3). A correction that moves the score is then one consistent pair of versions, and the gate of item 1 does not flag a corrected game as broken_score. |

## 10. Follow-up edits outside this page

Everything below is a proposal. Nothing in `schema/tables`, `config/state_machine.yaml`, `tools/state/`, `config/metrics.yaml` or the live requirements was edited. Change set: `schema/platform_changes.yaml` (proposed (not applied; proposal for the requirements session)).

### 10.1 The change set in numbers

| Part of the change set | Size |
|---|---|
| Audit for team-relative columns | 107 table specs and 3,002 columns scanned; 74 flagged in 16 tables = 59 changed + 7 kept as relative to the row's own team + 8 false hits |
| Renames the token scan cannot see | 14 in 5 tables; 6 definition fixes; 7 renames in `schema/global_metadata.yaml` |
| Columns added to existing tables | 22 in 7 tables |
| Existing columns redefined | 7 |
| New tables | 15 with 220 columns |
| Views | 17 |
| Proposals for the state machine | 8 |
| Proposals for the K09 harness | 9 |
| Text fixes to live requirement rows | 18 |
| Follow-up work | 14 |

The 36 proposals the four items wrote against each other's blocks and against other files (sections 4.9 to 7.9) each have a disposition: 17 applied, 11 in change set, 4 follow up, 2 open, 1 declined, 1 decided.

### 10.2 Text fixes to live requirement rows

| Row | Fix |
|---|---|
| R-MD-35 | the clause merged in from R-MD-22 ("MSU-relative fields exist only in derived tables and exports"): relative fields exist only in focus views of the query layer; state_frame and state_second are grains of the query layer and are neutral. |
| R-MD-17 | the clause merged in from R-MD-25: lands in \*\_home / \*\_away columns. |
| R-MD-28 | lands in \*\_home / \*\_away columns. |
| R-MD-02 | ball-control states are named home_ball and away_ball. |
| R-MD-24 | record time is exposed by the view from the catalogue (pbp_versions.known_at_utc, current_pointers.known_from_utc); content partitions hold no time. |
| R-SY-20 | replace "re-scored only where the changed clock range overlaps" by "only rows that differ from a full rebuild are reported as changed, no row that ends before the earliest changed instant differs, and only stages and metric values whose declared inputs changed are re-run". Add: a corrected version passes the game gate before it is served. |
| R-SY-20 | declared departures, so that nothing is dropped unseen. (1) The clauses on the official box (pulled again weekly, versioned, box diffs logged with old and new value) and the bound "dependent outputs re-run within 7 days" stay in the row unchanged; this pack designs and tests the play-by-play side only (ACC-DP-PV-10 not yet testable, OQ-DP-PV-8). (2) stat_corrections keeps its name with another content: served metric values that moved (metric_id, grain, old and new value, the two snapshot ids), not raw box cells (stat, old, new, seen_utc, source); an official box stat is served as a metric value, so a re-credit is a row there. (3) The clause merged in from R-SY-12 (every pull stored as a version with a content hash) is made exact by row N-SY-27 of the pack. |
| R-SY-13 | order_source gains canonical_rule; the source position is kept as source_order_index. |
| R-SY-06 | the source is the licensed play-by-play we hold (CBBD), not "ESPN PBP". |
| R-EN-19 | lineage is RESOLVED for every row and STORED per partition; only event, transition, segment, interval and aggregate rows carry key columns (agrees with R-DQ-04). |
| R-EN-11 | the clause merged in from R-EN-17 ("derived from content (source, game, type, clock, order, source row ID)"): a play-by-play event id is made from the source's own play id; derived rows from the event or transition that opened them; no id holds a clock or an ordinal. |
| R-EN-18 | the grain list is fixed at eleven (adds team_game, game, player_season); "computable now" is a named list of metric ids, not a flag count. The timing test merged in from R-EN-13 stays a Shall test of the row and gets a measure: ten named queries, each under 5 s over two games on the laptop (query_layer.schemas.common_queries of the pack; three of the seven queries the live text names by example need tables the lake does not hold yet). |
| R-EN-09 | the input keys of a stage are the hashes of the slices it declares (columns and rows it reads), not the output keys of whole upstream partitions. |
| R-EN-07 | the one layout; the storage lines of the table specs and the K09 harness layout follow it. |
| R-DQ-04 | the bound of 5 hops is on the manifest chain of a table that a snapshot binds; a change set and a stat correction may take one more; the row chain is bounded by the depth of the declared stage graph, checked by the lint. |
| R-MD-35 | the test is REPLACED, not extended, and each clause of the live test goes to a named row of the pack. "0 untyped transitions, 0 segment breaks on a non-MSU game": N-MD-36. "0 nulls in team-relative state": N-MD-36, counted as rows of a side-credited play type without a side. "The derived MSU-relative fields equal the team-neutral ones on 100 % of frames": N-MD-38 (focus views against the neutral rows). Added: the game gate (N-DQ-19): a game record, both sides present, every period covered, the final score equal to the record, points credited to the side that scored them. 0 untyped transitions and 0 segment breaks alone pass a game whose every row is credited to one team. |
| R-EN-19 | lineage resolves inside one snapshot; a partition that two snapshots share resolves to a different pull in each, so the manifest alone (the first writer) is not the answer. |
| R-IV-15 | possessions per side are counted from the state (every rise of the possession count, by the side in possession after it), not from changes of side. |

### 10.3 Proposals for `config/state_machine.yaml`

| Id | Where | Fault | Change | Measured | Serves |
|---|---|---|---|---|---|
| SP-1 | config/state_machine.yaml (pbp_mapping.lineups) | - | State the side rule of ALG-TN-2 and add integrity rule LIN-01 (an on-floor label that matches neither side is a break; the player is left out). | - | N-SY-22, R-MD-35 |
| SP-2 | config/state_machine.yaml (dimensions) | - | Mark possession_seq and chance_seq as ordinal dimensions (a position, not an identity) and say that basket_attacked_away is derived as the other basket. | - | R-EN-11, R-SY-20 |
| SP-3 | config/state_machine.yaml (pbp_mapping.ordering_fixes, ORD-03) | - | Name the last tie-break "source_order_index" (position inside the second in the pull) so that it is a stored column of the event, not the position in a list. | - | R-SY-13 |
| SP-4 | config/state_machine.yaml (T01, pbp_mapping) | The opening possession of the second half is taken from an arrow the play-by-play cannot follow (a held ball has no row), and an extra period without a jump-ball row opens no possession at all. | Open the first possession of every period after the first for the side of its first on-ball row (shot, turnover, the side fouled); set the arrow from it and mark both inferred. Type substitutions listed at the first clock of a period before the period starts. | results/platform_test/team_neutral.json#proposals.SP-4 | R-IV-15, R-SY-06 |
| SP-5 | config/state_machine.yaml (pbp_mapping.shooting_fouls), tools/state/k09_fold.py (functions \_foul, \_free_throw, reorder) | A foul is paired with free throws of the same clock second only. The pull puts 1 to 3 s between a foul and its free throws, between two free throws of one trip, and between an and-one basket and its foul. | Pair by sequence: the free throws that follow a foul with no on-ball row between belong to it, whatever the clock; an and-one keeps the possession of the basket open. The clock of the foul is the clock of the trip. | results/platform_test/team_neutral.json#proposals.SP-5 | R-SY-06, R-IV-15 |
| SP-6 | config/state_machine.yaml (T10, T12) | A trip by the side that did not hold the ball opens no possession for the shooters, and the last made free throw of a technical-foul trip gives the ball to the other side. | A trip is a possession of the shooting side when that side did not hold the ball. After a technical-foul trip the ball goes back to the side entitled at the interruption. | not measurable on the input rows; 18 POS-02 breaks at a free-throw trip remain after SP-5 | R-IV-15 |
| SP-7 | config/state_machine.yaml (pbp_mapping.ordering_fixes, ORD-03) | Inside one instant a timeout row listed after the substitutions made during it stays after them. | A timeout row sorts before the substitution rows of its instant. | results/platform_test/team_neutral.json#proposals.SP-7 | R-SY-13, R-SY-06 |
| SP-8 | config/state_machine.yaml (integrity) | No integrity rule looks at possessions. Points scored with no possession open and two possessions in a row for one side pass unseen. | Add POS-01 (every point lies in a possession) and POS-02 (inside a period possessions alternate), counted from the state, not from the changes. | results/platform_test/team_neutral.json#breaks.kinds | R-IV-15, N-DQ-19 |

### 10.4 Proposals for the K09 harness (`tools/state/k09_fold.py`)

| Id | Where | Fault | Change | Measured | Serves |
|---|---|---|---|---|---|
| HP-1 | tools/state/k09_fold.py (function lineups) | On-floor players are split by the team NAME of each entry; any label that is not the home name goes to the away side. Measured: one held game (P03) carries a label equal to neither team name on 4,040 entries; the mirror test fails on 8 lineup cells there and nowhere else. | Split by team id: build the map {team label -> side} from the same pull's rows that carry both a team label and a home flag (ALG-TN-2). A label outside the map is break LIN-01 and the player is left out. Never a default side. | - | R-MD-35, N-SY-22 |
| HP-2 | tools/state/k09_fold.py (function run_game) | The side of the focus programme is set from a literal team name. It is used only by the scorebug comparison. | Take focus_side (home, away or none) as an argument; a fold run needs none. | - | R-MD-35, N-MD-36 |
| HP-3 | tools/state/k09_fold.py (functions emit and finalise_ids), schema/tables/state_transitions.yaml | transition_id is made from the order index inside the second and from the source's surrogate row id. A row inserted in a second renumbers the later transitions of that second; a re-ingest at the source may change the surrogate id. | transition_id from (game, pass, trigger event id, ttype, k) with the trigger event id built from the source's own play id (cross_item.ids.transition_id). order_index stays a stored ordinal. | - | R-EN-11, R-SY-20 |
| HP-4 | private scorebug sample files read by ocr_vs_fold | The samples name their columns for one programme. | left / right in the samples; mapped through the bug template of the game. | - | R-MD-35 |
| HP-5 | tools/state/k09_fold.py (function ft_k_of_n and its callers) | The number of a free throw is read from the words "k of n". Nine held pulls use a wording without them. | When no free-throw row of a pull carries a number: number the free throws of one side in one trip by the score after the row, a made one before a missed one at the same score. | results/platform_test/team_neutral.json#proposals.HP-5 | R-SY-06, N-DQ-19 |
| HP-6 | tools/state/k09_fold.py (function Typer.run), config/state_machine.yaml (pbp_mapping.lineups) | The starting lineups are the on-floor list of the first row. Two held games list 9 players there and are wrong by one player for the whole game. | Seed from the first instant whose on-floor list has five and five. When the on-floor list has five and five and differs from the substitution-row lineup for lineup_resync_instants instants in a row, take the on-floor list and count one re-sync. | results/platform_test/team_neutral.json#breaks.kinds | N-SY-22 |
| HP-7 | tools/state/k09_fold.py (function possession_balance) | Counts a possession only when possession_team changes, so a second possession for the same side is not counted and the two sides always look balanced; extra periods are not counted. | Count every rise of possession_seq by the side in possession after it, per period. | results/platform_test/team_neutral.json#totals.game_facts | R-IV-15, N-DQ-19 |
| HP-8 | tools/state/k09_fold.py (function \_timeout) | A timeout during a try raises two counters for one event. | Raise one. | results/platform_test/team_neutral.json#breaks.kinds | R-SY-06 |
| HP-9 | tools/state/k09_fold.py (one lineup transition per instant, written at its last substitution row); cross_item.ids.transition_id | A transition written for a group of rows takes the last row in file order as its trigger. Two substitution rows that swap inside a second change no state, yet the lineup transition, its segments and its stints come back under new ids. | A transition written for a group of rows takes the smallest source play id of the group as its trigger. | results/platform_test/pbp_versions.json#reach - 12 of 111 swaps inside a second and 14 of 876 trials in all retract and insert a transition of equal content (proposal PP-PV-3 of the pack) | R-EN-11, R-SY-20 |

### 10.5 Follow-up work

| Id | From | Owner | Work |
|---|---|---|---|
| FU-1 | PP-QL-10 | registry owner | config/metrics.yaml: one value per id or a declared list of the values under an id; a parameter entry for the free-throw coefficient that sits in a formula text only; the count block (399 computable now) corrected to 402; a mark on each input that says which variant needs it; a grain field in place of the free-text level. |
| FU-2 | PP-QL-11 | baseline 6 | Make stat_corrections a stage of the query layer: it reads the snapshot before and the snapshot after a correction, asks every bound id and variant at the game grains through the entry point and writes the answers that differ, withdrawn values included (the reference is query_layer.served_corrections, tested). Its declared inputs are everything the entry point reads, the gate result and the official box among them; the stage graph, the lineage rule of a stat-correction row and the 876 trials follow. Until then ACC-DP-PV-9 is failed: the stored rows are scored with 44 stand-in expressions over the fold's box rows and do not equal what is served (measured on one correction per game). First in line when the freeze lifts (OQ-DP-PV-9). |
| FU-3 | PP-LN-5 | baseline 6 | tools/specgen/platform/pbp_versions.py: compare a new pull with the version under the current pointer (ALG-PV-1 as corrected in the pack), not with the version of the last pull row. |
| FU-4 | PP-LN-6, PP-LN-7 | production | One module per stage; the pass name and the source name in one shared module; new partitions counted from the writes, not by walking the lake. |
| FU-5 | PP-LN-8 | requirements session | Decide whether game_gate_results keeps state_version as a column (as stored by the prototype) or reads it from the catalogue. Recommended: the catalogue; the primary key becomes (game_id, pass). |
| FU-6 | PP-LN-10 | requirements session | Decide with OQ-DP-LN-4 whether pbp_plays.row_sha256 is stored at 16 characters. It is the largest lineage column (637,802 of 8,584,263 partition bytes). |
| FU-7 | OQ-DP-QL-1 | lead or Aldemir | Install DuckDB in the test environment and run the prepared session script; ACC-DP-QL-11 is not testable until then. |
| FU-8 | live_state_note | baseline 4 owner | config/live_state/core.yaml maps its fields to the old column names; it follows the renames of team_neutral.audit when they are applied. Six parsed scorebug columns stay home / away pending that owner. |
| FU-9 | ACC-DP-LN-1, ACC-DP-LN-7 | baseline 6 | tools/specgen/platform/lineage.py: draw the 1 % sample and the tamper targets from identities that hold no output key (table, game code, the row identity without a key, the position in the pointer log). Today two draws rest on an output key: the sample of served values (a lineage handle holds the snapshot id) and the partition files of the tamper test (a path holds the key). An edit to any code file a stage declares therefore moves them: lineage.py --check then reports the blocks sample_test and tamper as different while every acceptance number is equal (seen on 2 Dec after an edit of dplib.py; the samples of the other 17 tables did not move). Until it is done, lineage.json is written again with --run after such an edit. |
| FU-10 | review loop 1 PT-6 | baseline 4 owner (live state) | state_version has two definitions. Here (cross_item.ids): sv- plus the output key of stage state_fold, not stored in the rows of a content partition. In config/live_state/fields_meta.yaml (LS-KEY-03) and schema/live_state_changes.yaml: the first 16 hex characters of a hash over the ordered transitions, the config hashes and the model versions, with a provisional value open-&lt;run_id>-&lt;n>, stored as a column of state_segments, state_transitions, clock_map, state_frame and state_second. One id cannot have two hash rules, and a run id inside a content row breaks rule X-1. Proposed: the live-state files point to cross_item.ids, the stored columns become view columns, and an open (not yet final) state is a catalogue entry keyed by run id. Not edited by this baseline: the files are not ours. |
| FU-11 | review loop 1 PT-7 | baseline 4 owner (live state) | schema/live_state_changes.yaml adds record-time columns to content tables (state_transitions: confirmed_at_utc, known_video_ms, confirmed_video_ms, known_at_basis; known_at_utc on predictions, scoreboard_ocr and score_events). Rule X-6 of this pack keeps record time in the catalogue, or the byte-identical rebuild that ACC-DP-LN-6 proves is lost on the first live run. Proposed: a catalogue log keyed by (transition_id, run_id) for the times a live run knew and confirmed a transition; views join it. Neither file flags the clash today. Not edited by this baseline. |
| FU-12 | review loop 1 PT-14, OQ-DP-LN-1 | baseline 5 owner (views catalogue) | config/views/core.yaml: the inspector that serves R-EN-19 declares only run_records (run_id, model_versions, config_hashes, input_hashes, git_commit) as its lineage input. From those it cannot resolve one row or one served value. It should read v_lineage, stage_outputs.inputs and metric_value_log.lineage_handle. run_records stays beside stage_runs (OQ-DP-LN-1, closed: keep both). |
| FU-13 | review loop 1 PT-11 | baseline 4 owner (live state) | schema/live_state_changes.yaml (team_neutral.renames_this_pack_reads.margin) and config/live_state/fields_scoreboard.yaml read possessions.margin_start as margin_start_off. This change set now stores the two scores at the start (score_home_start, score_away_start); a margin relative to the offence is computed from them and the side of the row. |
| FU-14 | review loop 1 PA-02 | baseline 2 owner (state machine and K09 harness) | tools/state/k09_fold.py checks a made basket by the summed rise of the two scores only, so it cannot see points credited to the wrong side. The gate of this pack now checks the credit per period and side (ALG-TN-4 step 5). A per-row check in the typer was measured and is not proposed as it stands: the pull writes the running score a row late 0 to 5 times a game, so it would raise a break in 22 of 36 two-sided games. If the harness takes the check over, it should compare per instant or per period. |

### 10.6 Existing columns whose meaning changes

| Column | Fix | Why | Serves |
|---|---|---|---|
| `state_transitions.source_event_id` | event_id of the play row being typed when the transition was emitted, stated or inferred. Null only for the game-opened transition. It is the one event column of a transition and its lineage key (class key). | The first text of this change set added a second column (trigger_event_id) for the same fact. measured: results/platform_test/lineage.json#sample_test - 193 of 193 sampled transitions resolve through this one column. | R-EN-19, R-EN-11 |
| `state_transitions.supersedes_id` | Not written by a correction that comes from a new pull. The link from an old row to its new form is the change_sets row (same row_id under from_output_key and to_output_key). The column stays for corrections made by review inside one version (state_corrections). | A clean build of the corrected version has no old version to name; a stored value would make the incremental result differ from the clean build (rule X-1). measured: results/platform_test/pbp_versions.json#equality - 7,884 of 7,884 files equal the clean build without it. | R-SY-20, N-SY-25 |
| `state_transitions.state_version` | A column of the views, read from the partition key (sv- = the output key of stage state_fold). Not stored in the rows of a content partition. The same holds for state_segments.state_version. | The key of an output is not content: a comment in a code file gives the fold a new key and the same rows. measured: results/platform_test/lineage.json#selective_rerun - a changed harness file gives 148 outputs the same content under a new key. | R-EN-11, R-EN-09 |
| `state_transitions.known_at_utc` | A column of the views, joined from the catalogue (pbp_versions.known_at_utc through current_pointers.known_from_utc). Not stored in the rows of a content partition (rule X-6). | A stored time breaks the byte-identical rebuild. measured: results/platform_test/lineage.json#rebuild - 880 of 880 partitions equal in two builds. | R-MD-24, R-EN-16 |
| `events.possession_id` | The link from an event to its possession and chance is served by v_event (possession_key, chance_key: the possession whose closed transition range holds the transition the event triggered). It is not written into events. The same holds for events.chance_id. | events is upstream of possessions in the stage graph; writing the link back would be a cycle (N-EN-33). The prototype does not serve the two view columns yet (query_layer.schemas.not_served_yet; proposal PP-QL-8). | N-EN-33, R-EN-18 |
| `events.player_id_1` | The events stage writes the first three players of a row into player_id_1 to player_id_3, in the order of the source. The prototype stores one list column and v_event does not serve the players yet. | A view cannot index a list in the shared SQL dialect; every metric that needs a shooter per event waits on the scalar columns (proposal PP-QL-8). measured: results/platform_test/query_layer.json#coverage - 131 after-play-by-play entries of the registry name table shots first among the missing tables. | R-EN-18 |
| `possessions.margin_start` | Replaced by the two scores at the start, score_home_start and score_away_start (other_renames; the prototype stores exactly these). They are carried columns: their lineage is the earlier rows of the game (DD-LN-13), and a stage that does not read them declares a slice without them. The live-state change set still reads margin_start_off (follow-up FU-13). | Stored, a 1-point correction changes every later possession row; served by the view, every reader would recompute a running sum. The cost is rows marked changed, not time. measured: results/platform_test/pbp_versions.json#per_kind - a made 2 that becomes a 3 changes a median of 49 % of the possession rows and 0.6 % of the chance rows; a whole game re-folds in 0.08 s (results/platform_test/team_neutral.json#timing). | R-SY-20, R-EN-19 |

### 10.7 Every rename of the team-neutral change set

A stored column names a side as home or away (wide state columns, side enums) or by team_id (long tables). games.home_team_id and games.away_team_id are the only place a side meets a team. A column relative to the row's own team (opponent\_\*, own\_\*) may stay when the row carries team_id and the definition says so. Nothing stored is relative to one programme.

<details><summary><b>The 74 flagged columns, one disposition each</b></summary>

| Column | Action | New name or values | Why |
|---|---|---|---|
| `cv_events_unmatched.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `foul_state.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `foul_state.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `free_throws.ball_after` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `free_throws.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `free_throws.shooter_selection` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `free_throws.violation_team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `free_throws.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `lineup_stints.opponent_lineup_key` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `made_basket_events.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `made_basket_events.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `restarts.restart_team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `restarts.arrow_before` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `restarts.arrow_after` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `restarts.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `reviews.requested_by` | enum | values `head_coach_msu` to `head_coach_home`, `head_coach_opp` to `head_coach_away` | the coach is named by side |
| `reviews.score_delta_msu` | rename | `score_delta_home` | wide pair home / away |
| `reviews.score_delta_opp` | rename | `score_delta_away` | wide pair home / away |
| `reviews.possession_after` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `reviews.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `scheme_changes.opp_ppp_before` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `scheme_states.is_msu_defending` | drop | - | team_id already names the defending team; a focus view derives the flag |
| `scheme_states.msu_principle_flags` | rename | `principle_flags`, `principle_set_id` | the flags of any team under a named rule set; one programme's rules are one set |
| `score_events.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `score_events.event_kind` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `score_events.score_msu_after` | rename | `score_home_after` | wide pair home / away |
| `score_events.score_opp_after` | rename | `score_away_after` | wide pair home / away |
| `score_events.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `scoreboard_flags.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `scoreboard_flags.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |
| `state_frame.score_msu` | rename | `score_home` | state_machine dimension score_home |
| `state_frame.score_opp` | rename | `score_away` | state_machine dimension score_away |
| `state_frame.team_fouls_msu` | rename | `team_fouls_home` | state_machine dimension team_fouls_home |
| `state_frame.team_fouls_opp` | rename | `team_fouls_away` | state_machine dimension team_fouls_away |
| `state_frame.msu_bonus_state` | rename | `bonus_home` | state_machine dimension bonus_home |
| `state_frame.opp_bonus_state` | rename | `bonus_away` | state_machine dimension bonus_away |
| `state_frame.timeouts_msu` | rename | `timeouts_left_home` | state_machine dimension timeouts_left_home |
| `state_frame.timeouts_opp` | rename | `timeouts_left_away` | state_machine dimension timeouts_left_away |
| `state_frame.to30_left_msu` | rename | `to30_left_home` | wide pair home / away |
| `state_frame.to60_left_msu` | rename | `to60_left_home` | wide pair home / away |
| `state_frame.to75_left_msu` | rename | `to75_left_home` | wide pair home / away |
| `state_frame.to30_left_opp` | rename | `to30_left_away` | wide pair home / away |
| `state_frame.to60_left_opp` | rename | `to60_left_away` | wide pair home / away |
| `state_frame.to75_left_opp` | rename | `to75_left_away` | wide pair home / away |
| `state_frame.challenge_available_msu` | rename | `challenge_available_home` | state_machine dimension challenge_available_home |
| `state_frame.challenge_available_opp` | rename | `challenge_available_away` | state_machine dimension challenge_available_away |
| `state_frame.team_in_possession` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `state_frame.possession_arrow` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `state_frame.ball_control_state` | enum | values `msu_ball` to `home_ball`, `opponent_ball` to `away_ball` | the other four values stay |
| `state_second.score_msu` | rename | `score_home` | state_machine dimension score_home |
| `state_second.score_opp` | rename | `score_away` | state_machine dimension score_away |
| `state_second.team_in_possession` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `state_second.possession_arrow` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `state_second.share_msu_ball` | rename | `share_home_ball` | share of the second with the home team in control |
| `state_second.share_opponent_ball` | rename | `share_away_ball` | share of the second with the away team in control |
| `state_second.team_fouls_msu` | rename | `team_fouls_home` | state_machine dimension team_fouls_home |
| `state_second.team_fouls_opp` | rename | `team_fouls_away` | state_machine dimension team_fouls_away |
| `state_second.msu_bonus_state` | rename | `bonus_home` | state_machine dimension bonus_home |
| `state_second.opp_bonus_state` | rename | `bonus_away` | state_machine dimension bonus_away |
| `state_second.fouls_to_give_msu` | rename | `fouls_to_give_home` | wide pair home / away |
| `state_second.fouls_to_give_opp` | rename | `fouls_to_give_away` | wide pair home / away |
| `state_second.timeouts_msu` | rename | `timeouts_left_home` | state_machine dimension timeouts_left_home |
| `state_second.timeouts_opp` | rename | `timeouts_left_away` | state_machine dimension timeouts_left_away |
| `state_second.foul_trouble_msu` | rename | `foul_trouble_home` | wide pair home / away |
| `state_second.foul_trouble_opp` | rename | `foul_trouble_away` | wide pair home / away |
| `state_second.run_msu_2min` | rename | `run_home_2min` | wide pair home / away |
| `state_second.run_opp_2min` | rename | `run_away_2min` | wide pair home / away |
| `substitutions.opp_points_at` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `team_game_context.is_msu` | drop | - | a focus view derives is_focus = (team_id = focus_team_id); nothing stored knows a focus |
| `team_game_context.opponent_team_id` | keep | - | relative to the row's own team_id, not to one programme; the definition must say so |
| `timeouts.team` | enum | values `msu` to `home`, `opponent` to `away` | side enum as config/state_machine.yaml possession_team: home, away, none |
| `timeouts.left_after_msu` | rename | `left_after_home` | wide pair home / away |
| `timeouts.left_after_opp` | rename | `left_after_away` | wide pair home / away |
| `timeouts.licence_class` | false hit | - | the value computed_by_us holds the token "us"; it is a licence class, not a side |

</details>

<details><summary><b>The 14 renames the token scan cannot see</b></summary>

| Column | New name | Why |
|---|---|---|
| `state_frame.margin` | `margin_home` | defined as the focus programme's score minus the other; stored as score_home - score_away |
| `state_frame.players_on_floor` | `lineup_home`, `lineup_away` | positions 0-4 were one programme; two lists as the state_machine dimensions, each sorted by player id |
| `state_second.margin` | `margin_home` | as state_frame |
| `possessions.margin_start` | `score_home_start`, `score_away_start` | one fact in one form (rule X-5): the two scores at the start of the possession, home and away. A margin relative to the offence is a view value (focus_possession.margin_start_focus, or score of the row's side minus the other). Until 0.1.1 this change set also renamed the column to margin_start_off: two dispositions for one column, with opposite signs on away possessions. |
| `possessions.pre_win_prob` | `pre_win_prob_off` | relative to the offence; the name now says so |
| `scheme_changes.margin` | `margin_def` | relative to the defending team (the row's team_id); the name now says so |
| `scoreboard_ocr.score_home_raw` | `score_left_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.score_away_raw` | `score_right_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.team_fouls_home_raw` | `team_fouls_left_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.team_fouls_away_raw` | `team_fouls_right_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.bonus_home_raw` | `bonus_left_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.bonus_away_raw` | `bonus_right_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.timeouts_home_raw` | `timeouts_left_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |
| `scoreboard_ocr.timeouts_away_raw` | `timeouts_right_raw` | a scorebug has a left and a right team, not a home and an away team; home / away exists only after the join to the bug template of the game (R-FD-13) |

</details>

<details><summary><b>The 22 columns added to existing tables</b></summary>

| Column | Type | Definition | Serves |
|---|---|---|---|
| `games.home_away_source` | enum (espn_listing, cbbd_listing, official_box, manual) | Where the home / away listing of this game comes from. At a neutral site the listing is a convention, not a venue fact. | N-FD-20 |
| `events.source_play_id` | string | The source's own play id, as given (third part of event_id for play-by-play rows). Null for events that no source row states. | R-EN-11 |
| `events.source_order_index` | int16 | Position of the row among the rows of the same period and clock second in the pull, 0-based. The source order, kept as evidence; never the order used. | R-SY-13 |
| `events.order_index` | int16 | Position of the event inside its period and clock second after the canonical order rule (ORD-03), 0-based. An ordinal: a position, not an identity. | R-SY-13, R-SY-18 |
| `events.order_source` | enum (canonical_rule, video, source) | What fixed order_index. canonical_rule = ORD-03 of config/state_machine.yaml. | R-SY-13 |
| `events.side` | enum (home, away, none) | Side credited with the event; none for official stoppages and period ends. team_id is the same fact through games. | R-MD-35 |
| `events.occurrence` | int16 | 0-based count of earlier rows of the same pull with the same source_play_id. With source_play_id it is the key of a play row inside a version, and the lineage key of the event (class key). 0 on every row of the 37 held pulls. | R-EN-19, N-SY-23 |
| `raw_pulls.pull_id` | string | pl-... id of the pull (cross_item.ids.pull_id). | R-SY-20 |
| `raw_pulls.request_key` | string | The logical thing asked, without credentials: endpoint plus its sorted parameters. Two pulls of the same thing share it. | R-SY-20 |
| `raw_pulls.etag` | string | ETag header of the response, as received. | R-DQ-05 |
| `raw_pulls.sha256_received` | string | sha256 of the body exactly as received (equals sha256 unless identity fields were redacted). | R-DQ-05 |
| `state_segments.segment_id` | string | sg-... id from (game, pass, dimension, dim_key, opened_by_transition_id). Stable when only the end of the segment moves. | R-EN-11 |
| `possessions.possession_key` | string | po-... identity of the possession from the transition that opened it. possession_id stays the ordinal within the game (the prototype stores it under that name since 0.1.1). | R-EN-11 |
| `possessions.start_transition_id` | string | Transition that opened the possession (range lineage, from). | R-EN-19 |
| `possessions.end_transition_id` | string | Transition that closed it (range lineage, to). The range is closed: the closing transition is an input of the row, it gives the end clock and carries the points of what was open (DD-LN-7). | R-EN-19 |
| `chances.chance_key` | string | ch-... identity of the chance from the transition that opened it. chance_id stays the ordinal within the game and chance_number the ordinal within the possession. | R-EN-11 |
| `chances.possession_key` | string | Identity of the possession the chance belongs to. | R-EN-11 |
| `chances.start_transition_id` | string | Transition that opened the chance. | R-EN-19 |
| `chances.end_transition_id` | string | Transition that closed it. Included in the range (DD-LN-7). | R-EN-19 |
| `lineup_stints.stint_key` | string | st-... identity of the stint from (side, the transition that opened it). stint_num stays the ordinal. | R-EN-11 |
| `lineup_stints.start_transition_id` | string | Transition that opened the stint. | R-EN-19 |
| `lineup_stints.end_transition_id` | string | Transition that closed it. Included in the range (DD-LN-7). | R-EN-19 |

</details>

- events.home_score_after, events.away_score_after, events.on_floor_home, events.on_floor_away and events.home_win_prob_source are already home / away: the pattern every other table follows.
- Metric inputs: 25 distinct inputs of config/metrics.yaml read a column renamed here; 101 of 1,591 metrics use one. The registry owner renames them when the schema change is approved. A metric "for a team" reads the pair through the team-keyed view.
- Live game state: config/live_state/core.yaml maps its fields to the old column names (inventory.columns). It goes stale when this change set is applied. Owned by the baseline-4 agent; reported, not edited.

## 11. Journal

Files of this baseline:

- **pack:** config/data_platform.yaml (this file)
- **implementation:** tools/specgen/platform/ (dplib.py loader, lint and shared helpers; fold_all.py item 1; query_layer.py and sql/ item 2; lineage.py item 3; pbp_versions.py item 4; gen_doc.py and doc_template.md)
- **tests:** tests/platform/ (synthetic tests that run without private data; real-data smoke tests skipped when it is absent). conftest.py lifts one gate param for the 27-row hand-built games, the clock-gap cap, through fold_all.GATE_PARAM_OVERRIDES; the cap itself is tested with the value of the pack
- **results:** results/platform_test/ (team_neutral.json, query_layer.json, lineage.json, pbp_versions.json, integration.json, README.md - aggregates and game codes only)
- **doc:** docs/data/data_platform.md (generated by tools/specgen/platform/gen_doc.py; do not edit by hand)
- **schema changes:** schema/platform_changes.yaml (proposed, not applied)
- **inbox:** coord/requirements_inbox/013-data-platform-four-items.md (the proposed rows, ready for the requirements session)
- **private scratch:** ~/MSU-Alpha-3-private/work/platform_2026-11-11/&lt;label>/ (every Parquet file, lake, lineage table and run record built from licensed rows)

**Pack 0.1.0, 2026-11-11**

- First version of baseline 6. Four items as requirement rows: 7 rows for team-neutral storage, 8 for the query layer, 7 for lineage, 7 for play-by-play corrections; each with decisions (options rejected with the reason), schemas, numbered algorithms, params and acceptance rows that name the results key their prototype writes.
- One id and version scheme for all four items (cross_item.ids, 21 ids, implemented in tools/specgen/platform/dplib.py). New against the K09 harness: transition ids without clock and order index, segment ids from the opening transition, possession and chance keys from the opening transition, the state version as the output key of the fold, input keys as slice hashes.
- Team-neutral audit made executable: 74 columns flagged in 16 of 107 table specs, each with one disposition in schema/platform_changes.yaml (59 changed, 7 kept as relative to the row's team, 8 false hits). The lint fails when a column is flagged without a disposition or a disposition goes stale.
- Three places where this pack departs from the letter of a live row, each written as a proposal: R-SY-20 (clock range replaced by change set and declared inputs; measured), R-MD-24 (record time in the catalogue and the view, not in content rows), R-EN-09 (input keys are slice hashes). Nine contradictions between live rows are resolved under cross_item.resolutions.
- Not done here by design: the four prototypes and the generated page. Every acceptance row that needs a prototype is pending_prototype; three rows are not yet testable (a game of other teams, a real re-pull, DuckDB itself) with the reason and an open question each.

**Pack 0.1.0, 2026-11-20**

- The four prototypes ran on the 37 held games (tools/specgen/platform/fold_all.py, query_layer.py, lineage.py, pbp_versions.py). Of 43 acceptance rows 37 are met, 3 failed and are kept as failed (ACC-DP-TN-4 possession balance, ACC-DP-LN-9 storage cost, ACC-DP-LN-10 hop bound), 3 are not yet testable (a game of other teams, a real re-pull, DuckDB itself). Each item block holds its own journal.
- Integration. The 36 proposals the four items wrote against each other's blocks each have a disposition: 17 applied to the pack and the change set, 11 written to the change set as proposals for files this baseline may not edit, 4 listed as follow-up work, 2 open, 1 decided, 1 declined. cross_item gains rules X-11 to X-17 (closed ranges, lineage inside a snapshot, pointers that move together, declared reads, no write-back, the gate in every query, counts from the state), resolutions C10 to C15 and one vocabulary that the lint enforces.
- Change set completed: column_redefinitions (seven existing columns whose meaning changes in a content-addressed lake), tables snapshots and version_documents, 9 more columns on new tables and 17 on views, state-machine proposals SP-4 to SP-8, harness proposals HP-5 to HP-9, four more requirement-text fixes, eight follow-ups.
- Corrected on the way: the results file of item 1 in the header; events no longer carry a version id; a range is closed in the definitions of the change set (it said exclusive); ALG-PV-1 compares a new pull with the version under the current pointer; fold_time_per_game_s is the value of the public results file (0.08 s); dplib reads the latest game record and takes a hyphen in a scratch label.
- results/platform_test/integration.json written (tools/specgen/platform/dplib.py --integration): the stored columns of the prototype lake against the spec, and the numbers the four results files share. The generated page, the README of the results folder and the inbox file were not written on this day; see the entry of 2 Dec.

**Pack 0.1.0, 2026-12-02**

- Generated texts written by tools/specgen/platform/gen_doc.py (prose of the page from doc_template.md; --check compares all three with a fresh build): docs/data/data_platform.md, results/platform_test/README.md and coord/requirements_inbox/013-data-platform-four-items.md. Every number on them is read from this pack, the change set or a results file. Before writing, the tool runs the lint and checks that every requirement row, acceptance row, decision, algorithm, param, table, view, rule, break kind, proposal and open question is on the page, that every link has its heading and that no table row lost a cell.
- Change set: every new table and every view now says why it exists, every view and every state-machine and harness proposal names the requirement rows it serves, and the team-neutral block names its rows. The lint (dplib.\_changes_say_why) fails when a why or a requirement id is missing and when an N- id is not a row of this pack.
- The four prototypes were run again with --check after these edits (dplib.py is a code file every stage declares, so every output key is new). Items 1, 2 and 4: the results file equals a fresh run. Item 3: every acceptance number is equal, but two blocks of lineage.json differ, because the sample of served values and the partition files picked by the tamper test are drawn from ids and paths that hold an output key. lineage.json was written again with --run on 2 Dec: 1,841 of 1,841 sampled rows resolve as before; what moved is which 56 served values were drawn (34 raw files reached, was 33), which five partition files were changed, and the wall times (run records hold 92 % of the first build, was 93 %; a planned second run takes 1.3 %, was 1.4 %). Follow-up FU-9 of the change set makes the draw independent of the code version.
- Not done, listed as follow-up work in the change set: FU-2 (the 876 correction trials on the real SQL of the query layer; they ran on stand-in expressions) and FU-3 (pbp_versions.py compares a new pull with the last pull row, not with the version under the current pointer).

**Pack 0.1.1, 2026-12-02**

- Review loop 1. Three independent reviewers (attack, evidence, trace) reported 27 findings. Each was reproduced before it was touched; 27 of 27 reproduce. 25 are applied in this baseline, each behavioural change with a test that fails on the old code; one of the 25 (PA-03) is applied by changing the claim, not by building the missing stage. 2 are not applied because their fix lies in the live-state baseline (PT-6, PT-7: follow-ups FU-10 and FU-11); the parts of PA-02, PT-11 and PT-14 that lie in files of other baselines are follow-ups FU-14, FU-13 and FU-12. Nothing of another baseline was edited. One row changed status: ACC-DP-PV-9 from met to failed. Two rows were added: ACC-DP-QL-15 (met) and ACC-DP-PV-10 (not yet testable). Acceptance now: 45 rows, 37 met, 4 failed, 4 not yet testable (was 43: 37, 3, 3). All four prototypes ran again on the 37 games.
- PA-01 (blocker). Wrong: the game gate passed a game with a whole period, or the middle half of its rows, removed; the final score is read from the running score of the last row, which missing rows leave intact. Changed: ALG-TN-4 step 3 (coverage), param gate_max_clock_gap_s = 120 s, status broken_coverage, two columns of game_gate_results. Evidence: the reviewer's attacks on P01 and P10 give broken_coverage (were ok_with_gaps); held games: largest stretch without a row 43 s, 0 periods missing, no status changed; tests test_gate_a_game_with_a_period_removed_is_broken_coverage, test_coverage_measures_the_longest_stretch_of_clock_without_a_row, test_gate_the_clock_gap_cap_of_the_pack.
- PA-02 (major). Wrong: 10 made baskets moved to the other side passed the gate with box points off by 21 a side; the harness checks only the summed rise of the two scores. Changed: ALG-TN-4 step 5 (credit, per period and side), column points_credited_equal. Evidence: the attack gives broken_attribution from the first moved basket; held games: equal in 36 of 37, P03 off by 58. The reviewer's per-row rule was measured and not taken (it would fail 22 of 36 two-sided games: the running score lags a row). Limit stated in the row: two equal baskets exchanged inside one period pass. The typer itself is not ours: follow-up FU-14.
- PA-03 (major). Wrong: ACC-DP-PV-9 was met against 44 stand-in expressions, not against what the query layer serves. Changed: the row is failed; N-DQ-22 says what served means; query_layer.served_corrections is the tested reference; check_sessions measures the stored rows against it. Evidence: 4,546 served answers changed on 3,748 keys over 37 corrections; the stored rows hold 163 of those keys, miss 3,585, and hold 323 keys that did not change. Not fixed: the stage itself (FU-2, OQ-DP-PV-9).
- PA-04 (major). Wrong: a season ratio took its numerator from a game whose denominator was not served (one team: 119.239 against 116.04 from its own game rows). Changed: the complete-row rule in the compiler and, in its own code, in the second computation (ALG-QL-2 step 5, ALG-QL-4 step 1); answers carry n_rows_left_out. Evidence: the reviewer's driver now gives 116.04 at both grains; 0 game answers with some components and not others; 81 season rows leave a game row out and say so; 54,830 of 54,830 rows still equal the second computation.
- PA-05 (major). Wrong: the focus_possession macro served 131 rows per team of the game that failed the gate. Changed: the gate predicate in the macro; the reference view of item 1 takes the gate row. Evidence: 0 rows for that game; 0 of 49,310 cells differ.
- PA-06 (minor). Wrong: a partition file changed by hand with its row count kept was served under the old snapshot id. Changed: a session compares the sha256 of every bound file with its manifest (ALG-QL-1 step 5). Evidence: the reviewer's tamper script now stops with E-MANIFEST; opening a session over 37 games takes 1.2 s median (0.32 s before).
- PE-1 (major). Wrong: a quarter of the correction evidence showed versions the gate of item 1 takes out, and no row said so. Changed: the gate runs on every corrected version; results key gate; ALG-PV-7 step 6; ACC-DP-PV-3, PV-4, PV-9 and OQ-DP-PV-5 state the counts. Evidence: 216 of 876 corrected versions are broken_score (both score kinds, 108 each), 12 trials are on P03, 648 stay served; with the game record corrected all 216 pass.
- PE-2 (major). Wrong: a game record was found only in a file named for one programme's schedule; any other game stopped the run. Changed: the loader reads any games file by game id; a game without a record is pbp_status missing_record in item 1 and is listed and skipped by items 2 to 4; ACC-DP-TN-9 states the coupling. Evidence: with the files renamed the run completes (was KeyError); tests with renamed and missing record files.
- PE-3 (minor). Wrong: "1.1 % of a game's derived rows is recomputed" named the size of the change set as the compute. Changed: the measure is the share of rows changed, in the pack, the results keys, the README, the page and the inbox; the compute is reported beside it. Evidence: median 1.08 % of rows change; a median of 98.1 % of rows is rewritten.
- PE-4 (minor). Wrong: ACC-DP-TN-7 could only fail on P03, and did not say that its caps were fitted to the games it is measured on. Changed: the row says so and names OQ-DP-TN-4 as applied before answered; six made-up failing games are in its threshold; new question OQ-DP-TN-7.
- PE-5 (minor). Wrong: hop counts in three unstated units. Changed: rule X-18; item 4 counts to the raw pull and walks a stint through its segment. Evidence: 6 hops for a player box row in items 3 and 4 alike (item 4 said 4); ACC-DP-PV-7 and ACC-DP-LN-8 name their unit.
- PE-6 (minor). Wrong: the re-score check read its newer values from the incremental lake and could not see an undeclared input. Changed: the newer values come from the clean lake. Evidence: with participant_ids left out of the declared slice of the box stage the check turns red (it stayed green); 876 of 876 on the real run.
- PE-7 (minor). Wrong: the number of ACC-DP-QL-10 gave the largest session opening as the largest call. Changed: both maxima are named.
- PT-1 (major). Wrong: the pack was written against rev 563; in rev 759 its proposed ids N-EN-23 to 26 and N-SY-21 share numbers with live rows. Changed: N-EN-22..30 are N-EN-27..35, N-SY-21..25 are N-SY-22..26; requirement.checked_against, live_max and merged_rows; a lint that fails on a clash; R-EN-23 and R-EN-25 are read against the pack (resolutions C16 and C17, question OQ-DP-X-4).
- PT-2 (major). Wrong: the pack rewrote R-SY-12 and R-EN-17 and fixed R-MD-22, which rev 759 has merged into R-SY-20, R-EN-11 and R-MD-35. Changed: the R-SY-12 row is N-SY-27 (splits R-SY-20), the R-EN-17 row sharpens R-EN-11, the text fixes name the merged-into rows, C7 and C13 are restated, and every list of ids in the pack and the change set is free of merged ids (lint).
- PT-3 (major). Wrong: the Shall timing test of R-EN-18 was moved to a Should row with another measure, unsaid. Changed: it is a Shall test of R-EN-18 again (ACC-DP-QL-15, ten named queries over two games); N-EN-32 stays as a Should on top. Evidence: the slowest of the ten takes 0.002 s on the shim.
- PT-4 (major). Wrong: the R-SY-20 rewrite dropped the official box, the 7-day bound and the meaning of stat_corrections without a word. Changed: the clauses are back in the row as carried over, with two params and ACC-DP-PV-10 (not yet testable); the departures are declared in the row, in the text fixes and in inbox 013; N-DQ-22 says why box re-credits and metric values share one table; OQ-DP-PV-8 asks who designs the box side.
- PT-5 (major). Wrong: the R-MD-35 test was replaced while the fix said extended, and "0 nulls in team-relative state" had no test. Changed: the test says it replaces the live one and where each clause went; N-MD-36 counts rows of a side-credited play type without a side. Evidence: 0 of 17,251.
- PT-6 and PT-7 (major). Not applied: the fix lies in the live-state baseline. state_version has a second definition there (a hash over the transitions, stored as a column, with a run id in a provisional value), and its change set adds record-time columns to state_transitions, against rules X-1 and X-6 here. Changed here: cross_item.ids.state_version says it is the one definition, rule X-6 says where live record time goes (a catalogue log keyed by transition and run), follow-ups FU-10 and FU-11 for that owner.
- PT-8 (major). Wrong: N-DQ-19 and ALG-TN-4 said the gate writes the pbp_status column of the games table; rule X-15 and the change set said no stage does, and the change set still added the column as stored and non-null. Changed: game_gate_results holds the status, v_game serves it, the two columns are out of the column additions of games; the lint now fails on any text that names the column as a column of games.
- PT-9 (major). Wrong: was_published was written into a partition whose key does not name the log it was read from. Changed: the column is out of stat_corrections; view v_stat_correction joins the log at read time. Evidence: correct, revert, show, correct again: the stage is skipped as cached and the view shows every row as published (test).
- PT-10 (major). Wrong: change_sets and stat_corrections store output keys and snapshot ids against rule X-1, undisclosed. Changed: rule X-1 defines three kinds of table; the two are kind between; the lint checks every new table (a content table with a key column fails unless it is the one declared breach, game_gate_results.state_version, FU-5).
- PT-11 (minor). Wrong: possessions.margin_start was renamed margin_start_off and, in the same file, redefined as two stored scores. Changed: one disposition, the two scores (rule X-5); follow-up FU-13 for the live-state file that reads the old name.
- PT-12 (minor). Wrong: the run record and v_lineage named counts otherwise than the spec, and the check read the prototype's names. Changed: names of the change set in the record; the check reads them from the change set; lint for views and structs; output_key added to stage_runs.
- PT-13 (minor). Wrong: ordinal_columns and two views named columns schema/tables does not have, v_chance served the number inside the game as chance_number, and v_event declared two reads for five. Changed: possession_id and chance_id in the param, the views and the stored prototype tables; chance_number is listed as not served; v_event declares its reads. Side effect, stated: 7 registry entries of the computable-now list, and 1 of the after_pbp list, move from needing a column to bindable (76 and 182, were 69 and 189).
- PT-14 (minor). OQ-DP-LN-1 is closed (keep both, as views_studio and live_state already do). The inspector of the views catalogue cannot resolve a row from the inputs it declares: follow-up FU-12 for its owner; not edited here.
- Not a finding: on 2 Dec the owner's commit e0ea4f7 dropped three columns from schema/tables (players, rosters). The audit now scans 3,002 columns in 107 tables (3,005 before); 74 are flagged as before. The registry text changed in the same commit: 0 of the 70 bindings went stale and the coverage counts did not move.
- For the tests only: the hand-built games have 27 rows, so their clock has stretches of over a thousand seconds without a row. The tests lift the clock-gap cap for them through fold_all.GATE_PARAM_OVERRIDES (one entry, set in tests/platform/conftest.py, empty in every run of a prototype). The cap itself is tested with the value of the pack. One assertion of an older test was changed and is named here: tests/platform/test_pbp_versions.py asserted at most 5 hops in the old unit of item 4; in the unit of the pack the count is 6, which is what ACC-DP-LN-10 already reports as failed.

<details><summary><b>Team-neutral storage: 13 entries</b></summary>

- 2026-11-20: Prototype written and run on the 37 held games (tools/specgen/platform/fold_all.py). The results file is results/platform_test/team_neutral.json, the name the task gives. The pack header named another file until the integration of 20 Nov.
- 2026-11-20: Gate, step 5 and gate_max_spec_fault_breaks: the first text failed a game on one spec fault. Reading the breaks showed 24 kinds to be typing faults of ours, present in 33 of 36 two-sided games; 3 games would have passed. The cap of 0 now covers the machine gate only; typing faults count with the source gaps under one cap and keep their class (OQ-DP-TN-4).
- 2026-11-20: Possession rule: the evidence said 0 of 37 games exceed a difference of 1. Counted from the state, 12 of 36 do (largest 3). The research count used the harness function, which skips a possession opened for the side already in possession (HP-7). POS-01 and POS-02 are now counted as breaks (SP-8).
- 2026-11-20: Mirror test: N-MD-37 said "with the same row ids". True for transitions. A segment id holds the dimension name, so ALG-TN-3 step 2 computes it again after the swap. Focus views: side_focus and site_focus follow the listing and come out exchanged; every other cell is equal (N-MD-38, ALG-TN-3 step 5).
- 2026-11-20: Break kinds: ALG-TN-6 step 1 dropped the transition and the flow state from the kind. They are kept: "T12 from S2" and "T08 from S3" have different causes. Five kinds were mixed after 20 instances; six context rules split them. Three methods are named (read, measured, family). Gap kinds duplicate_rebound and row_order added.
- 2026-11-20: Game record: dplib.GameRef.load_record gives the first pull that names a game; for 2 games that is a schedule pull with 0-0, and the gate said broken_score. fold_all.game_record reads the latest pull. N-DQ-19 now says a record that is not final is reported, not repaired.
- 2026-11-20: Proposals SP-4 to SP-8 and HP-5 to HP-8 are written in team_neutral.proposals, because this item may not edit schema/platform_changes.yaml. Three of them are tried on the input rows and measured; the stored state is folded without them.
- 2026-12-02: Review loop 1, PA-01. The gate passed a game with a whole period or the middle half of its rows removed (reproduced on P01 and P10: ok_with_gaps), because the final score is read from the running score of the last row, which missing rows leave intact. New step 3 of ALG-TN-4 (coverage) and param gate_max_clock_gap_s = 120 s; new status broken_coverage. The same attacks now give broken_coverage. Held games: largest clock stretch without a row 43 s, every period starts at its full clock and ends at 0, so no held game changes status.
- 2026-12-02: Review loop 1, PA-02. The gate passed a game with 10 made baskets moved to the other side (reproduced: ok_with_gaps, box points off by 21 a side). New step 5 (credit): per period the points on each side's scoring rows equal the rise of that side's score. The attack now gives broken_attribution from the first moved basket. The reviewer's per-row rule was measured and not taken: the pull writes the running score a row late 0 to 5 times a game, so 22 of 36 two-sided games would fail it. Stated limit: two equal baskets exchanged inside one period pass.
- 2026-12-02: Review loop 1, PE-2. The loader found a game record only in a file named \*\_games_msu\*; with the files renamed the run stopped with KeyError (reproduced). dplib now reads any games file by game id, a game without a record is pbp_status missing_record in the results, and the other three prototypes list and skip it. The coupling is written into ACC-DP-TN-9.
- 2026-12-02: Review loop 1, PE-4. ACC-DP-TN-7 now says that its caps were fitted to the 37 games it is measured on and that OQ-DP-TN-4 is applied before it is answered; six made-up failing games are part of its threshold. New open question OQ-DP-TN-7.
- 2026-12-02: Review loop 1, PT-5 and PT-8. The R-MD-35 test is said to replace the live test, and each live clause names the row that carries it; "0 nulls in team-relative state" is now counted (0 of 17,251 side-credited rows without a side). N-DQ-19 and ALG-TN-4 no longer say that the gate writes the games row: game_gate_results holds the status and v_game serves it; the two status columns are out of the column additions of games.
- 2026-12-02: Review loop 1, PA-05 (item 1 side). focus_possession and focus_second take the gate row and give no row of a game that failed the gate; ALG-TN-5 step 4 and N-MD-38 say so.

</details>

<details><summary><b>One SQL query layer by metric id: 15 entries</b></summary>

- 2026-11-20: Prototype written and run on the 37 held games (tools/specgen/platform/query_layer.py, 11 view files, 2 macro files, 70 bindings). All acceptance rows that can be tested are met; ACC-DP-QL-11 stays not yet testable.
- 2026-11-20: Engine: DuckDB is not installed. The SQL text is run by SQLite through a shim, not re-implemented in pandas (DD-QL-10). Consequence for the text: no list column is read in SQL, every division is cast, no FILTER clause (a condition is a CASE inside the aggregate).
- 2026-11-20: R-EN-18 and N-EN-30: the entry point gained the argument variant. The registry holds several values under one id in 14 of the 70 ids bound; "one id, one value" does not hold (DD-QL-7).
- 2026-11-20: N-EN-29: grain_base may name the team row and the player row; component filters are gone (CASE in the expression); regrain gained extreme. The compiled text no longer depends on the call: filters, keys and cuts are optional predicates bound at run time, so binding_hash is one per (metric, grain, variant).
- 2026-11-20: N-EN-28: "every binding reads one grain view" stays, and so the player view carries team and other-team totals (PP-QL-2) and the team view the season and the tip time (PP-QL-1).
- 2026-11-20: ALG-QL-1: a pin is resolved from the pointer logs, not from manifests. Output keys are content, so two state versions share partitions below the fold and a manifest names only the first (DD-QL-9). The first text of ACC-DP-QL-7 asked for three distinct snapshot ids; a pin to the old version binds the outputs of the as-of session and must carry the same id, so the row now asks for that.
- 2026-11-20: ALG-QL-4: no_data also when an input column is null on every row (a variant on the publisher's possessions in a game without an official box). Undefined is kept for a zero denominator.
- 2026-11-20: New: the game gate in the query layer (DD-QL-8), the box mode of a session and the box source on the answer (DD-QL-4), acceptance rows 12 to 14.
- 2026-11-20: Hooks in files of other items: pbp_versions.py takes a stage table and a pipeline as arguments of stage_versions, run_record, run_pipeline and register_pull (defaults unchanged); its table list is extended at import by four tables of this item. fold_all.py and dplib.py are unchanged.
- 2026-12-02: Review loop 1, PA-04. A season rate took its numerator from a game whose denominator was not served (reproduced: one team of the game that failed the gate, offensive rating 119.239 at the season grain against 116.04 from its own game rows). The compiler now applies the complete-row rule (ALG-QL-2 step 5, ALG-QL-4 step 1): a row that lacks a component enters no component and is counted on the answer. The second computation applies the same rule in its own code. New check: 0 game answers hold some components and not others.
- 2026-12-02: Review loop 1, PA-05. The focus_possession macro served 131 rows for each team of the game that failed the gate while the entry point answered no_data (reproduced). The macro now carries the gate predicate; the reference view of item 1 takes the gate row, so the comparison can see a served row. New check: 0 macro rows of a failed game.
- 2026-12-02: Review loop 1, PA-06. A partition file changed by hand with its row count kept was served under the same snapshot id and lineage handle (reproduced: field goals made 36 before, 41 after). Opening a session now compares the sha256 of every bound file with its manifest and raises E-MANIFEST.
- 2026-12-02: Review loop 1, PE-7 and PT-3. The number of ACC-DP-QL-10 called the largest session-opening time the largest call; it now gives both. The Shall timing test of the live R-EN-18 (ten common queries over two games) had been moved to a Should row with another measure without a word; it is back as a Shall test of R-EN-18 with ten named queries (ACC-DP-QL-15), and N-EN-32 stays as a Should on top.
- 2026-12-02: Review loop 1, PT-13. v_chance served the number of a chance inside the game under the name chance_number, which schema/tables defines as the number inside the possession. The prototype now stores and serves the schema names (possession_id, chance_id); chance_number is listed as not served yet.
- 2026-12-02: Review loop 1, PA-03 (measurement). served_corrections compares every answer of the game grains before and after a correction; check_sessions sets it beside the stat_corrections rows the stage of item 4 wrote. The result is in ACC-DP-PV-9, which is now failed.

</details>

<details><summary><b>Row lineage: 13 entries</b></summary>

- 2026-11-20: Range class: closed, not half-open. The closing row gives the end clock and carries the points of what was open. Found by the brute-force list on the first hand-built game; 13,245 of 13,322 range rows differ when read half-open (DD-LN-7).
- 2026-11-20: Carried columns added (DD-LN-13). A possession row holds the score at its start, its number and often its side from before its range. First seen as one miss in the second hand-built game; on the held games 112 possessions take their side from an earlier transition, and in 13 the earlier transition decides whether the row exists.
- 2026-11-20: Rule class: per column (DD-LN-8). A count of 0 and a transition the fold infers are declared empty cases.
- 2026-11-20: Lineage is resolved inside a snapshot and confirmed by a run record (DD-LN-9); the manifest input list names the first run only. ALG-LN-2 rewritten. The flagged set of the tamper test follows (DD-LN-10); reachability over-flags the other version of the same game.
- 2026-11-20: ALG-LN-1: a planned second run (step 2), every input names its partition, pointers move together (step 9). N-EN-35 added for the pointers.
- 2026-11-20: Stage graph rewritten to what the code declares: three ingest stages added, raw_file is the only source, reads corrected (lineup stints do not read possessions; the gate and the change sets read events; the box stage reads stints, not segments). Two checks of declarations added (ALG-LN-8) and the declarations completed in the code of items 2 and 4.
- 2026-11-20: lineage_max_hops: the text "the longest chain here is 4 hops" was wrong. Measured 5 to 8. ACC-DP-LN-10 split from ACC-DP-LN-2 and marked failed.
- 2026-11-20: ACC-DP-LN-9 failed: the planned 20 % cap is missed at 28.7 %. The cap is kept as written.
- 2026-11-20: Decision DD-LN-1, the edge table: the reason "many times the rows" was not measured. Measured: 5 edges a row, 29 % of the partition bytes. The reason is restated.
- 2026-12-02: Review loop 1, PT-12. The run record of the prototype named three things otherwise than the change set (rows for n_rows on inputs and outputs, git_files_not_at_commit for n_code_files_not_at_commit, planned only when true), and ACC-DP-LN-5 checked the prototype's own names. The record now carries the names of the change set; run_record_check reads the field list from the change set (22 fields of a record, 5 of an input, 6 of an output) and counts a missing name on any input or output. v_lineage names n_rows; the lint rejects a count named rows in a view or in a struct.
- 2026-12-02: Review loop 1, PE-5. Three rows gave hop counts in three unstated units (4, 4 and 6 to 8 for the same chains). Rule X-18 defines the hop once; item 4 walks a lineup stint through its segment as ALG-LN-2 does and counts to the raw pull (6 for a player box row, as here); ACC-DP-LN-8 and ACC-DP-PV-7 say which row their count starts from.
- 2026-12-02: Review loop 1, PT-14. OQ-DP-LN-1 is closed (keep both); the gap in the inspector of the views catalogue is follow-up FU-12 for its owner.
- 2026-12-02: Review loop 1, PA-04 (item 3 side). The lineage of a served value reads the complete-row rule of the compiler: a grain row that lacks a component was not aggregated and is no input of the value.

</details>

<details><summary><b>Play-by-play corrections: 14 entries</b></summary>

- Run of 20 Nov 2026: 876 synthetic corrections and 37 controls on 37 games. No check failed. The spec changed where the prototype could not be built as written, as listed below.
- ALG-PV-1 step 4: the fold input of a version is the hash of the list of row hashes, so the first stage below the parse can take its input key from stored columns. Steps 7 and 8 added (rows out of clock order, fields without a class, a pull without a body).
- ALG-PV-2 step 5: "moved" is now the rank among the rows of the second that are in both versions. Under the first wording (source_order_index differs) an inserted row would make every later row of its second "moved", so the diff of an insert would report more than the edit. Step 6: the earliest changed instant ignores timing fields too, and a latest changed instant is kept.
- ALG-PV-4 step 6: supersedes_id is not written. It cannot be: the incremental result must equal a clean build, and a clean build has no old version. Step 2 says how a slice is hashed when order is content and how an ordinal dimension is read as a mark.
- ALG-PV-5 steps 2 and 3: affected values are found by moved column and by the role of the row a binding reads. The first rule (every key of a changed table) recomputed 76,160 of 144,912 values to find 11,421 changes; the column rule recomputes 11,753. The full recompute of step 5 is the proof either way.
- ALG-PV-6: the score shift inside the instant of the edit, the on-floor rule (the lineup at the start of an instant, read from the harness), the other-team fields of a foul, the list of what was edited, the control and the revert are now written down. ALG-PV-7: the files of skipped tables are named as part of check (a); rows after the changed range are counted.
- Params: ordinal_columns and control_trials_per_game added; the evidence of field_classes, predicted_dimensions, ordinal_dimensions, synthetic_trials_per_game_kind and fold_time_per_game_s now names this run (the last one named a results file that no prototype writes).
- Read against the brief: check (b) of the lead's brief ("only rows whose clock range overlaps the change differ") is reported, not enforced. It fails in 253 of 876 trials. What is enforced is its causal half (0 rows before the change) and equality with a clean build.
- Review loop 1 (2 Dec 2026), PE-1. The trials never ran the game gate of item 1 on the corrected version. Run now: every trial of the two score kinds gives a version the gate marks broken_score (reproduced: 108 and 108, plus the P03 trials), because the synthetic edit moves the running score and not the game row. The gate status is reported per kind (results key gate), the shares are split into versions that stay served and versions that are withdrawn, and ACC-DP-PV-3, PV-4, PV-9 and OQ-DP-PV-5 say so. The four checks hold for those trials as before; what does not hold is that their values would be served.
- Review loop 1, PE-3. "A median of 1.1 % of a game's derived rows is recomputed" named the size of the change set as if it were the compute. The measure is renamed share of rows changed everywhere (results keys, summary, ALG-PV-7, the page), and the compute is reported beside it: the share of derived rows rewritten and the stages run.
- Review loop 1, PE-5 and PE-6. Hops are counted in the unit of rule X-18 (to the raw pull, a stint through its segment). The check of ACC-DP-PV-9 took its newer values from the lake the incremental run wrote; with an input of the box stage left undeclared it stayed green while the re-credited rebounds were missing (reproduced). The newer values now come from the clean lake, and the mutation turns the check red (tests/platform/test_pbp_versions.py).
- Review loop 1, PT-9 and PT-10. was_published was written into the stat_corrections partition from the log of served values, which the key of the partition does not name: correct, revert, show a value, correct again, and the cached partition still said false. The column is gone from the table; view v_stat_correction joins the log when it is read. change_sets and stat_corrections store output keys and snapshot ids against the first wording of rule X-1; they are now kind between, a kind the rule defines and the lint checks.
- Review loop 1, PA-03. ACC-DP-PV-9 was met against 44 stand-in bindings over the fold's box rows, not against what the query layer serves. Measured in the query layer on one correction per game: the stored rows miss served values that moved and hold rows for values that did not move. The row is now failed, with the numbers; N-DQ-22 says what served means; query_layer.served_corrections is the reference the stage must write (follow-up FU-2, OQ-DP-PV-9).
- Review loop 1, PT-4 and PT-2. The rewrite of R-SY-20 had dropped the official box and the 7-day bound without a word, and rewrote R-SY-12, which the live text has merged into R-SY-20. The box clauses and the bound are back in the row as carried over, with params box_repull_interval_days and rerun_within_days and a row that is not yet testable (ACC-DP-PV-10, OQ-DP-PV-8). The former R-SY-12 row is N-SY-27, a split of R-SY-20; N-DQ-22 splits R-SY-20 too and says why box re-credits and metric values share one table.

</details>
