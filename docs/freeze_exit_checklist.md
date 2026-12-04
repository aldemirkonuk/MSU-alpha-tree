# Freeze-exit checklist

Date: 2026-12-03. Version 0.1.0. Status: proposal (baseline 8 of 8).
Last run of the checker: 2026-12-04T05:29Z, at commit d5741a2, private store present.

This page is generated from `config/freeze_exit.yaml` and `results/freeze_exit/status.json` by `tools/specgen/freeze_exit/gen_doc.py` (prose from `tools/specgen/freeze_exit/doc_template.md`). Do not edit it by hand. Sections 1 and 2 are for Aldemir and take about ten minutes to read. The rest is the record.

## The verdict

1. **25 blocking items are open**: 2 for Aldemir, 23 for the sessions.
2. 19 of them are checked by the machine and fail on the last run, so the checker exits 1. The other 6 are read by a person or cannot be checked on this machine.
3. **Next action, yours:** answer the 2 questions of section 1 (5 min). The sessions do not wait for you: their next step is step 4 of the exit sequence: guards first: .gitignore gaps closed, a hook or CI in place, the three hygiene scans green, the held-out register recorded, and one split by game named on every build page.

Aldemir lifted the build freeze on 3 Dec 2026, before this checklist was finished. The 18 items that blocked the lift were decided that day (docs/decisions/2026-12-03_freeze_lift.md). This pack is therefore what that page calls it: the list of open items carried into the build. It still states what a clean exit needs, who owes each thing and how it is checked. An item marked blocking now blocks the build step named in its "blocks" line, not the lift.

## 1. Aldemir's list: what blocks on you

Each line is a question with the recommended answer. "Yes to recommended" is a full answer. Say it in chat; the lead session writes it down where the check looks.

**Decisions**

- [ ] **FX-B-03** (3 min). Does the NBA SportVU 2015-16 data stay a research-only source, with the large derived file moved out of the public repo?
  - Recommended: Keep it as a research-only source. The row says: in use, licence unclear, research only. Every threshold tuned on it carries the research-only tag (R-RG-04). The large derived file moves to the private store; the repo keeps aggregates.
  - Why: The register calls its licence unclear, yet it is the truth behind the identity acceptance and the movement calibration, and a large file of derived numbers is in the public repo.
  - Until you answer, this is held: the next public commit of numbers derived from it (the results of identity 0.3.0 are the first).
- [ ] **FX-B-16** (2 min). May a program read ESPN at all? Decision D39 of 19 Oct says no ESPN in the collector. The market table of 3 and 4 Dec lists the ESPN odds feed as on. Which holds?
  - Recommended: Write down which holds. If the feed stays on: the schedule and odds endpoints only, a low request rate, raw rows private, and D39 marked as changed by him. If not: the source stays off, like the registry collector.
  - Why: Decision D39 of October said no ESPN in the collector, and the board flags that ESPN terms forbid automated collection. The market-sources table of 3 and 4 Dec turns the ESPN public odds feed on. Both stand in the repo.
  - Until you answer, this is held: running the ESPN source of the market collector.

Total: 5 min for 2 items.

## 2. Also yours: does not block

Nothing here holds up a build step. The rows are in the order of the first-week plan. "Yes to all recommended" answers every row that has a recommended answer; the rows without one need a fact or an action from you.

|  | Item | Question or action | Recommended | Your time | By when |
|---|---|---|---|---|---|
| [ ] | FX-B-05 | Does the intake log of the two downloaded broadcasts stay in the public repo? | No. The manifest and the footage columns move to the private registry; the repo keeps counts only. | 2 min | day 1, in the sitting. Until he answers, no new intake record enters the repo (stream B keeps its records in the private store). |
| [ ] | FX-B-06 | May LICENSES.md record the B1G+ recordings as your decision: source, private research use, never redistributed, with the date? | Yes, one line on the existing row. | 1 min | day 1, in the sitting |
| [ ] | FX-B-07 | Is this the KenPom record: the scraper is not used, and what was pulled stays private and unused? | Yes. A paid subscription is a separate, later choice. | 1 min | day 1, in the sitting |
| [ ] | FX-B-08 | Is this the status of an MSU film agreement: none exists and none is requested? | No agreement, none requested. No MSU-owned film is used, only public broadcasts and his own recordings. R-RG-09 is excluded for now and tracked. | 1 min | day 1, in the sitting |
| [ ] | FX-B-10 | Does a vision gate (G1 to G8) pass only when the lower end of its 95 % interval, minus a stated tolerance, meets the target? | Yes. | 2 min | before P0.9 closes (FX-I-08) |
| [ ] | FX-B-12 | Which hypothesis candidates are registered first, and with what sample size each? | Batch 1: the candidates that need only play-by-play or market data. H10 two-sided, home and away apart. Sample sizes from the power table of the gold plan. | 5 min | before P0p runs a hypothesis baseline |
| [ ] | FX-B-14 | How many hours a week will you label? | State the real number, however small. | 1 min | before the game list of P0.9 is fixed (FX-I-08) |
| [ ] | FX-E-06 | Press Export in every browser address where you labelled, so your labels get a second copy. |  | 10 min | day 1, before anything else touches the review tool |
| [ ] | FX-E-14 | Save the permission message from Polymarket into the private folder (markets/permissions), as you did for Kalshi. (Last run: markets/permissions/polymarket_2026-12-04.txt is still a placeholder.) |  | 2 min | day 1, in the sitting |
| [ ] | FX-I-02 | Read the list of rule values with their citations and mark it verified (when the session hands it over). |  | 20 min | days 2 and 3 |
| [ ] | FX-B-11 | Is the live document reordered into the ten categories of the keeper? | Yes, as its own revision after the export, ids unchanged. | 1 min | after the export (FX-A-06) |
| [ ] | FX-B-15 | Confirm or correct the 56 turnover labels of gold v0 that a session decided without you (private review page, then Export). | Do it after the export of FX-E-06, so no label is lost. | 40 min | before any gold v0 number is quoted as gold |
| [ ] | FX-C-05 (item of the sessions) | Accept, with one line each, every baseline version that is newer than the one you accepted on 3 Dec (the finding names them). (Last run: identity 0.3.0 (accepted 0.2.0); views 0.1.1 (accepted 0.1.0); gold_v1 0.1.1 (accepted 0.1.0).) |  | 2 min | when the identity and views rounds close; before stream C starts |
| [ ] | FX-C-11 (item of the sessions) | If you watch the next MSU game live: note the wall-clock second of the tip against a synced clock, for the delay measurement. |  | 10 min | the next MSU game that can be watched live |
| [ ] | FX-D-11 (item of the sessions) | May the identity change set be applied as the sixth, after the five you approved on 3 Dec? (Last run: not applied: 16 of 16 columns and 7 of 7 new tables missing from schema/tables (23 in all).) |  | 1 min | order 6; before stream C stores an identity row |
| [ ] | FX-E-09 | Record two or three games of this season at 1080p and 59.94 frames a second. |  | not timed | before the identity gold set (M2); the first set is built on the 720p pool and says so |
| [ ] | FX-I-08 | Read the labelling guide (docs/data/gold_v1_guide.md), say reviewed, and confirm the game list. |  | 1 h | week 2 |
| [ ] | FX-E-03 | Rotate the CBBD key once more, add the new one to the keychain yourself (the command is on the decision page), and drop the Parse key. |  | 10 min | when he chooses (he said "later" on 3 Dec; the decision page asks once more on 4 Dec); before a second machine needs the key |
| [ ] | FX-E-07 | About 94 GB of recordings exist once, on Drive. Name a place for a second copy, or say "one copy is accepted". (Your answer also closes FX-J-08.) |  | 5 min | first week |
| [ ] | FX-E-10 | Download the 2025-26 NCAA rules book into the private rules folder. |  | 5 min | before P0.1 covers the 2025-26 games (FX-I-02) |
| [ ] | FX-E-12 | Are the permission requests (Sports-Reference, Massey) and the CBBD data report sent, or dropped? |  | 12 min | first week |
| [ ] | FX-F-08 | Clear space on the Mac when this fails: a run that fills the disk stops every session. (Last run: 11 GB free; 15 GB wanted.) |  | 15 min | checked on every run |

Total: 3 h 26 min for 21 items; 1 h 26 min without the long ones (FX-I-02 20 min, FX-B-15 40 min, FX-I-08 1 h). Not timed: FX-E-09.

## 3. What the sessions do

### 3.1 On your answers

| Your item | How your answer is recorded | What the sessions can then close |
|---|---|---|
| FX-B-03 | He answers yes or no to the recommended line. The lead writes the register row and the date. | FX-E-02 (LICENSES.md has a row for every data source already pulled or named in the configs) |
| FX-B-16 | He says in one line which holds. The lead writes it into the ESPN row of LICENSES.md and marks D39 as changed, with the date and his words. | FX-E-02 (LICENSES.md has a row for every data source already pulled or named in the configs) |
| FX-B-05 | He answers yes or no to the recommended line. | FX-I-07 (P0.8 Storage and run records: the Drive layout, the first-build schemas and the run-record format pass a dry run) |
| FX-B-06 | He says yes; the lead adds the line to the footage row with the date. The method stays in the private store. | FX-I-06 (P0.7 Rights: the register is complete and the rights rules are written) |
| FX-B-07 | He says yes; the lead writes the register row. | FX-E-02 (LICENSES.md has a row for every data source already pulled or named in the configs) |
| FX-B-08 | He confirms the recommended text; the lead writes it into LICENSES.md. | FX-I-06 (P0.7 Rights: the register is complete and the rights rules are written) |
| FX-B-10 | He reads the one line and says yes or no. | FX-I-08 (P0.9 Gold-v1 protocol: Aldemir has reviewed the labelling guide, the label tool is in the register and the game list is fixed) |
| FX-B-12 | He says yes to the recommended batch or names another; the lead writes the ids into config/hypotheses.yaml. | FX-A-07 (config/hypotheses.yaml holds the same hypothesis ids as the live registry) |
| FX-B-14 | He states one number. The lead records it in config/gold_v1/core.yaml and re-runs the budget. | FX-I-08 (P0.9 Gold-v1 protocol: Aldemir has reviewed the labelling guide, the label tool is in the register and the game list is fixed) |

### 3.2 Without waiting for you

Every blocking item of a session that is open, in the order of the exit sequence (section 8). The last column is what the checker found on its last run.

| Step | Item | Owner | Must become true | Holds up | Finding of the last run |
|---|---|---|---|---|---|
| 4 | FX-D-27 | sessions | docs/build/MISSION.md and docs/build/ARCHITECTURE.md both name the one split by game, rule E-SPLIT-1. | the first bake-off or fit that reads a game (stream B) | docs/build/MISSION.md: lacks 'E-SPLIT-1'; docs/build/ARCHITECTURE.md: lacks 'E-SPLIT-1' |
| 4 | FX-H-05 | sessions | .gitignore keeps out web video, captions, secret files and text extracted from the rule books. | video work inside the repo folder (stream B) | .gitignore would let these in: clip.webm, captions.vtt, .env, key.pem, docs/rules/rules_book.txt |
| 7 | FX-F-01 | sessions | pyproject.toml declares every third-party package imported under src/, tools/ and tests/. | a reproducible environment (FX-F-03) and the green suite (FX-F-05) | imported but not declared in pyproject.toml: PIL, cv2, torch, transformers |
| 7 | FX-F-02 | sessions | The lock file is tracked and locks every declared package. | a reproducible environment (FX-F-03) | declared but not locked: duckdb, numpy, pandas, pyarrow, scipy |
| 7 | FX-F-03 | sessions | The recipe in the README builds a working environment from the lock file on a clean checkout. | a second machine or a cloud session running the tests | read by a person, not by the machine (not started) |
| 7 | FX-F-04 | sessions | No test imports, by bare name, a tool module that exists in several tool folders on the import path. | the green suite (FX-F-05) | tests import by bare name modules that exist in several tool folders on sys.path: gen_doc, harness |
| 7 | FX-F-05 | sessions | The whole test suite collects and passes in one command, and the run is no older than seven days. | any refactor of freeze code and the first promotion of a seed | no result file: run check.py --run-tests (results/freeze_exit/tests.json) |
| 8 | FX-D-15 | sessions | schema/global_metadata.yaml stamps home and away, not MSU and opponent. | the first stored row of any stream | schema/global_metadata.yaml: lacks 'score_home', schema/global_metadata.yaml: lacks 'score_away', schema/global_metadata.yaml: still holds 'score_msu' (1x) and 4 more |
| 8 | FX-D-24 | sessions | The appearance-card table holds no protective-equipment column (owner decision 5 of 11 Nov). | identity code that reads appearance cards (stream C) | columns still has ['sleeves', 'leg_sleeves', 'tape'] |
| 9 | FX-D-01 | sessions | Every schema change set parses and adds columns only to tables that exist or that a change set declares new. | applying any change set | schema/tables_proposed_changes.yaml: columns for tables that do not exist: player_card_template |
| 9 | FX-D-02 | sessions | No column is proposed by two change sets. | applying the second of any two change sets that share a column | 4 proposed twice with different types: possessions.frontcourt_entry_s, possessions.garbage_time_ctg_adapted, possessions.garbage_time_wp and 1 more |
| 9 | FX-D-03 | sessions | No proposed column is relative to one team (msu or opponent in its name). | applying schema/tables_proposed_changes.yaml and schema/live_state_changes.yaml | 6 proposed columns are relative to one team: state_second.largest_lead_msu, state_second.largest_lead_opp, state_second.secs_since_fg_msu and 3 more |
| 9 | FX-D-04 | sessions | It is decided in one place whether record-time columns (known_at_utc, confirmed_at_utc, known_video_ms, state_version) are stored in content tables. | applying schema/live_state_changes.yaml (FX-D-08) | read by a person, not by the machine (open) |
| 9 | FX-D-05 | sessions | schema/named_spots_changes.yaml is written against the current named-spot pack. | applying the first change set (FX-D-06) | read by a person, not by the machine (not started) |
| 9 | FX-D-12 | sessions | The edits that three packs queue on config/state_machine.yaml and on the K09 fold have had one owner pass. | the first commit of the production state fold (stream E) | 17 of 17 rows not done: SP-1, SP-2, SP-3, SP-4, SP-5, SP-6 and 11 more |
| 9 | FX-D-13 | sessions | One file lists the tables of the first build, and every table on it is declared. | the first schema commit of stream E and P0.8 (FX-I-07) | schema/first_build.yaml does not exist |
| 11 | FX-E-01 | sessions | LICENSES.md has a row for every third-party library the code imports. | P0.7 (FX-I-06) | no row for: duckdb, numpy, opencv-python, pandas, pillow, pytest, pyyaml, scipy, torch, transformers |
| 11 | FX-E-02 | sessions | LICENSES.md has a row for every data source already pulled or named in the configs. | P0.5 and P0.7 (FX-I-05, FX-I-06) | no row for: CollegeBasketballData, KenPom, Torvik, ESPN |
| 11 | FX-E-04 | sessions | No tracked code rebuilds the game registry from ESPN. | P0.2 (FX-I-03) | still there: src/msu_alpha/data/espn_registry.py |
| 11 | FX-E-05 | sessions | Every model weight, dataset and download tool used on video has a register row before its first result is committed. | committing a bake-off result (stream B) | read by a person, not by the machine (open) |
| 13 | FX-C-01 | sessions | Every pack lint passes. | any build step that reads a pack as its contract | gold_v1: gllib.py exit 1; no lint command: movement_grammar, identity |
| 13 | FX-C-02 | sessions | Every generated page and picture equals the output of its generator. | any check-in that shows him a pack page | identity: gen_doc.py exit 1; gold_v1: gen_doc.py exit 1 |
| 13 | FX-C-03 | sessions | The version and date printed on each generated page are those of its pack. | any check-in that shows him a pack page | docs/data/identity_pack.md: page 0.2.0, pack 0.3.0; docs/data/gold_v1_plan.md: page 0.1.0, pack 0.1.1; docs/data/gold_v1_guide.md: page 0.1.0, pack 0.1.1; docs/data/gold_v1_sets.md: page 0.1.0, pack 0.1.1 |

## 4. What waits for film or for MSU staff

None of these blocks a step of P0. Each has a place where it will be settled.

| Wait | What | Settled by | First needed by | Who |
|---|---|---|---|---|
| W-01 | Named spots: capture radii, band edges, cut angles, lift / drift / fill timing, zone and press anchors | first labelled MSU games (named spots page, section 12) | P1 | sessions |
| W-02 | Identity: legible-read rate, repeat-misread rate, substitution timing against video, re-identification on masked crops | gold sets on the first labelled MSU game | M2 | sessions |
| W-03 | Movement grammar: tracker noise, first step, reaction time, matchup model refit, everything at 59.94 fps | tracks on MSU film and the R-ST-10 labels | P3 | sessions |
| W-04 | NCAA press and trap rules (two placeholder values) | labelled NCAA presses in the review tool | P4 | Aldemir |
| W-05 | Elevator decision test (relative 40 % against absolute 0.5 m) | gold labels | P3 | sessions |
| W-06 | Whistle and horn recall; intermission length; whether cues restart the inferred clock limit | recordings already held | P2 | sessions |
| W-07 | Delay of the play-by-play feed and of the stream against real time | one live MSU game with an outside time reference (FX-C-11) | P8 | sessions |
| W-08 | Coach-quiz pass marks, pose error at broadcast distance, load coverage and drift values | the first processed games | P1 | sessions |
| W-09 | One tape measure on a real court; short corner and "elbow extended" on film | a court visit and footage | P1 | Aldemir |
| W-10 | ShotTracker player ids for MSU home games as identity truth | MSU staff | M2 | MSU staff |
| W-11 | Recording standard (1080p, 59.94 fps, main wide camera) agreed with whoever records MSU games | MSU staff | P1 | MSU staff |
| W-12 | Staff words: zone names, hard against soft switch, pick-up point edges, MSU set names | MSU staff; parameters until then | P3 | MSU staff |
| W-13 | Timeout purposes, coach reactions, Synergy play types, staff as viewers | MSU staff | P8 | MSU staff |
| W-14 | CCA officials manual before officials' mechanics are labelled | the manual, private store only | P2 | Aldemir |

Open items owned by MSU staff: FX-E-11. None is blocking.

## 5. How to read the rest

What must be true for the exit from the freeze to be clean, in ten sections (A to J). Each item is one sentence that is true or false, with its owner, its check and its status. Auto items are run by tools/specgen/freeze_exit/check.py and their status is written by that tool, never by hand. Manual items name what the owner looks at and says.

131 items: 80 checked by the machine, 51 by a person. 84 open, 30 done, 17 not started.

- **Keys of an item.** statement, why, owner, kind, check, blocking, blocks or when, effort, depends_on, status, evidence. Decisions also carry recommended and unblocks. Risks carry acceptable_because and reopens_when. An item that costs Aldemir time carries ask: the line the page puts in front of him. asked_in names the item whose answer also closes this one.
- **Owner.** aldemir (only he can do it), session (a Claude session; the lead unless a stream owns the path), msu_staff, requirements_session (the keeper of the live document).
- **Blocking.** true: must be true before the build step named in "blocks". false: may close later; "when" names the day of the first week or the milestone.
- **Status.** done, open, not_started or not_applicable. For an auto item the checker writes it: pass is done, fail is open, and "cannot be checked on this machine" stays open.
- **Effort.** Time of the owner, not of the machine.
- **Day 0.** 2026-12-03 (the lift). Day 1 is the first working session after it.

The principles of the exit:

- **P1.** The requirements are signed off: one named revision, with its scope, and the open lists attached.
- **P2.** Every decision that changes what is built first is made and written where the builder reads it.
- **P3.** Nothing built in the first week has to be thrown away because of an item that was still open.
- **P4.** The repo is reproducible and clean: declared dependencies, one command that checks it, no private data, no copyrighted file.
- **P5.** What waits for film or for MSU staff is named, has a place where it will be settled, and blocks no step of P0.
- **P6.** A decision is not closed until the file it changes says so. Every decision of 3 Dec that changes a file has a check on that file.
- **P7.** Nothing here is typed in about another pack. Versions, open questions and verdicts are read from that pack when the checker runs.

## 6. The seven other packs on the last run

Read from each pack by the checker when it ran. Nothing in this table is typed in.

| Baseline | Pack | Version | Date | Status line of the pack (start) | Open, with a recommended answer | Open, other | Free text | Closed |
|---|---|---|---|---|---|---|---|---|
| 1 | named spots | 0.3.4 | 2026-11-20 | proposal under the build freeze; canonical source for every spot, zone and position label | 0 | 0 | 0 | 0 |
| 2 | movement grammar | per family |  |  | 0 | 0 | 65 | 0 |
| 3 | identity | 0.3.0 | 2026-12-02 | proposal under the build freeze (baseline 3 of 8) | 0 | 15 | 0 | 0 |
| 4 | live state | 0.1.1 | 2026-11-20 | proposal under the build freeze (baseline 4 of 8) | 22 | 0 | 0 | 7 |
| 5 | views | 0.1.1 | 2026-12-03 | proposal under the build freeze (baseline 5 of 8) | 35 | 0 | 0 | 8 |
| 6 | data platform | 0.1.1 | 2026-12-02 | proposal under the build freeze (baseline 6 of 8) | 31 | 0 | 0 | 1 |
| 7 | gold v1 | 0.1.1 | 2026-12-04 | plan for the build that started on 3 Dec 2026, when the owner lifted the build freeze (baseline 7 of 8; docs/b | 19 | 0 | 0 | 0 |

## 7. The items, section by section

### A. Requirements sign-off

The live document is the source of truth. One revision is signed; the public copy follows it.

10 items, 7 done, 0 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-A-01 | One revision of the live requirements is signed off, and the sign-off names its scope. | Aldemir | yes: P0 as a whole | auto: Rows 1 and 5 of the decision page each carry a decision. | done (pass) | 2 rows decided in docs/decisions/2026-12-03_freeze_lift.md |
| FX-A-02 | coord/PROTOCOL.md states one freeze state, lifted, with its date, and holds no second lifting rule. | Aldemir | yes: the runner loop | auto: The file says BUILD FREEZE LIFTED and neither old lifting rule. | done (pass) | 1 file(s) as required |
| FX-A-03 | The freeze exceptions that were given only in chat are written in coord/PROTOCOL.md as dated history. | sessions | no: done at the lift | auto: The history section names the three exceptions. | done (pass) | 1 file(s) as required |
| FX-A-04 | No row of the live requirements still carries the marker "pending sign-off". | requirements session | yes: the public export (FX-A-06) | auto: Count of the marker in the private working copy of the live document is 0. | done (pass) | 0 rows carry 'pending sign-off' |
| FX-A-05 | Every requirement edit approved on 3 Dec (CH-240 to CH-307) is applied to the live document, or superseded by name. | requirements session | yes: the public export (FX-A-06) | auto: The keeper's change log (private) lists every CH id from 240 to 307 as applied or superseded. | done (pass) | 67 applied and 1 superseded of 68; revision after: 902 |
| FX-A-06 | docs/requirements.md is a scrubbed export of the signed revision: it names the revision, holds the requirement ids of the live document and no private path. | sessions | yes: every task file that cites a requirement id for a session that cannot read the private copy | auto: The file names its revision in its first lines, holds at least 800 requirement ids (the same set as the live copy when that is readable) and none of the forbidden strings. | done (pass) | 873 ids, revision named, nothing private |
| FX-A-07 | config/hypotheses.yaml holds the same hypothesis ids as the live registry. | sessions | no: before P0p runs a hypothesis baseline (H3, H4, H10) | auto: Ids of the file against the ids in the hypothesis section of the live copy (or 25 when that copy is not readable). | open (fail) | config/hypotheses.yaml holds 10 ids; the live registry holds 25; missing H11, H12, H13, H14, H15, H16 and 9 more |
| FX-A-08 | Every requirement id cited by a pack exists in the live requirements. | sessions | no: on every run of the checker | auto: Every R- id found in the pack files is one of the ids of the live copy. | done (pass) | every R- id cited by the packs is one of the 873 live ids |
| FX-A-09 | Section 39 of the live document lists as open only questions that are still open. | requirements session | no: day 2, in the same batch as FX-A-04 | manual: The keeper ticks or rewords each row and cites the decision; the lead reads section 39 and finds no answered question listed as open. | open | Inventory of 3 Dec, rows C-01 to C-15 (private work folder). |
| FX-A-10 | Every requirement row carries its phase tag. | requirements session | no: day 5 (the phase-gates section says: after sign-off) | manual: The keeper reports the number of rows without a phase tag; it is 0. | not started | Live document, section "Phase gates": "Phase tags on individual rows come later". |

### B. Decisions

One list. The 18 that blocked the lift are decided. What is left for Aldemir is ordered for one sitting in step 5 of the exit sequence: the short answers first (about 15 minutes), then the ones that cost him time.

16 items, 4 done, 2 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-B-01 | Each of the 18 decisions that blocked the lift has a recorded answer. | Aldemir | yes: P0 as a whole | auto: The decision page has 18 rows and each carries a decision. | done (pass) | 18 rows decided in docs/decisions/2026-12-03_freeze_lift.md |
| FX-B-02 | No pack lists as open a question whose recommended answer was accepted on 3 Dec. | sessions | no: as each pack is next touched; all by day 5 | auto: In every pack, the number of open_questions rows that are open and carry a recommended answer is 0. Read from the packs at run time. | open (fail) | still marked open with a recommended answer: live_state 22, views 35, data_platform 31, gold_v1 19 |
| FX-B-03 | Aldemir has restated, with the facts in front of him, whether NBA SportVU 2015-16 data stays a research source and whether numbers derived from it stay public. | Aldemir | yes: the next public commit of numbers derived from it (the results of identity 0.3.0 are the first) | manual: He answers yes or no to the recommended line. The lead writes the register row and the date. | open | LICENSES.md row "NBA SportVU 2015-16 mirrors"; results/identity_test/sportvu_harness.json. |
| FX-B-04 | The source of the game registry is decided: CBBD and public release files, not ESPN (decision D13). | Aldemir | yes: P0.2 (FX-I-03) | auto: The decision table of 19 Oct has a choice in row D13 (A: rebuild from CBBD). | done (pass) | D13: A |
| FX-B-05 | Aldemir has decided whether the intake log of the two downloaded broadcasts stays in the public repo. | Aldemir | no: day 1, in the sitting. Until he answers, no new intake record enters the repo (stream B keeps its records in the private store). | manual: He answers yes or no to the recommended line. | open | results/w3_intake/video_manifest.csv; registry/games.csv (footage columns). |
| FX-B-06 | LICENSES.md records the B1G+ recordings as his decision: source, private research use, never redistributed, date. | Aldemir | no: day 1, in the sitting | manual: He says yes; the lead adds the line to the footage row with the date. The method stays in the private store. | open | LICENSES.md row "Broadcast footage". |
| FX-B-07 | The KenPom record says one thing: the scraper is not used, and what was pulled stays private and unused. | Aldemir | no: day 1, in the sitting | manual: He says yes; the lead writes the register row. | open | coord/BOARD.md (KenPom rows of October); LICENSES.md has no KenPom row. |
| FX-B-08 | The status of an MSU film agreement is written down (decision D44). | Aldemir | no: day 1, in the sitting | manual: He confirms the recommended text; the lead writes it into LICENSES.md. | open | docs/requirements_review/decisions_d01_d45_ab.md (D44). |
| FX-B-09 | DuckDB is the engine of the query layer, and pyproject.toml declares it. | sessions | no: decided on 3 Dec with the recommended answers of the data platform; installing it is FX-F-09 | auto: pyproject.toml names duckdb. The choice itself is in config/data_platform.yaml (Parquet files are the truth, DuckDB reads them) and was accepted with the recommended answers on 3 Dec. | done (pass) | 1 file(s) as required |
| FX-B-10 | Aldemir has seen that a vision gate G1 to G8 passes on the lower end of its 95 % interval minus a stated tolerance (gold plan, follow-up FU-02). | Aldemir | no: before P0.9 closes (FX-I-08) | manual: He reads the one line and says yes or no. | open | config/gold_v1/core.yaml, follow_ups FU-02. |
| FX-B-11 | It is decided whether the live document is reordered into the keeper's ten categories. | Aldemir | no: after the export (FX-A-06) | manual: He says yes or no. | open | docs/requirements_review/keeper_2026-11-11/ (the new tree). |
| FX-B-12 | Aldemir has named which hypothesis candidates are registered first and the sample size of each. | Aldemir | no: before P0p runs a hypothesis baseline | manual: He says yes to the recommended batch or names another; the lead writes the ids into config/hypotheses.yaml. | open | Live document, hypothesis candidates tab (not exported); board row of 20 Oct. |
| FX-B-13 | It is decided for this season whether a paid odds history is bought. | Aldemir | no: decided on 4 Dec | auto: The market-sources table of the decision page has a decision in the row "Paid odds history". | done (pass) | Paid odds history: Off |
| FX-B-14 | Aldemir has stated how many hours a week he will label. | Aldemir | no: before the game list of P0.9 is fixed (FX-I-08) | manual: He states one number. The lead records it in config/gold_v1/core.yaml and re-runs the budget. | open | docs/decisions/2026-12-03_freeze_lift.md, "Four that still need something from you", item 1. |
| FX-B-15 | Aldemir has confirmed or corrected the 56 turnover labels of gold v0 that a session decided without him. | Aldemir | no: before any gold v0 number is quoted as gold | manual: He works through the 56 items in the private review page and presses Export. The lead reads 56 confirmed or corrected. | open | docs/decisions/2026-12-03_freeze_lift.md, "Four that still need something from you", item 2. |
| FX-B-16 | One record states which ESPN endpoints may be read by a program, and why that is allowed. | Aldemir | yes: running the ESPN source of the market collector | manual: He says in one line which holds. The lead writes it into the ESPN row of LICENSES.md and marks D39 as changed, with the date and his words. | open | docs/requirements_review/decisions_d01_d45_ab.md (D39); docs/decisions/2026-12-03_freeze_lift.md, table "Market sources"; coord/BOARD.md (ESPN terms rows of October). config/markets.yaml keeps the ESPN source off and says it waits for his own confirmation. |

### C. Baselines 1 to 7

Each baseline was accepted on 3 Dec as "version X, open items listed". These items say what each still lacks. Versions, lint results and open counts are read from the packs when the checker runs.

15 items, 1 done, 3 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-C-01 | Every pack lint passes. | sessions | yes: any build step that reads a pack as its contract | auto: Each lint command of the packs block exits 0 (named spots at a 0.5 m grid step). | open (fail) | gold_v1: gllib.py exit 1; no lint command: movement_grammar, identity |
| FX-C-02 | Every generated page and picture equals the output of its generator. | sessions | yes: any check-in that shows him a pack page | auto: Each page check of the packs block (gen_doc --check, gen_svg --check, gen_wireframes --check) exits 0. | open (fail) | identity: gen_doc.py exit 1; gold_v1: gen_doc.py exit 1 |
| FX-C-03 | The version and date printed on each generated page are those of its pack. | sessions | yes: any check-in that shows him a pack page | auto: The first lines of each page name the version and the date of the pack file. | open (fail) | docs/data/identity_pack.md: page 0.2.0, pack 0.3.0; docs/data/gold_v1_plan.md: page 0.1.0, pack 0.1.1; docs/data/gold_v1_guide.md: page 0.1.0, pack 0.1.1; docs/data/gold_v1_sets.md: page 0.1.0, pack 0.1.1 |
| FX-C-04 | Every results file carries the pack version it was built from, and that version is the current one. | sessions | no: day 3; identity when its 0.3.0 round closes | auto: Each results file of the packs block holds a version field equal to the pack version. | open (fail) | results/identity_test/sportvu_harness.json: built from 0.2.0, pack is 0.3.0, results/live_state_test/measured_sensors.json: no version, results/live_state_test/full_read_earlier.json: no version, results/gold_test/budget.json: built from 0.1.0, pack is 0.1.1, results/gold_test/sampler.json: no version |
| FX-C-05 | Each baseline on disk is at the version accepted on 3 Dec, or its newer version has its own acceptance line. | sessions | no: when the identity and views rounds close; before stream C starts | auto: The table "Baselines as accepted" against the version each pack file holds. | open (fail) | identity 0.3.0 (accepted 0.2.0); views 0.1.1 (accepted 0.1.0); gold_v1 0.1.1 (accepted 0.1.0) |
| FX-C-06 | No pack or generated page still says it is a proposal under the build freeze. | sessions | no: as each pack is next touched; all by day 5 | auto: No status line of a pack file and no page header holds the phrase. | open (fail) | 20 files still say 'under the build freeze': config/named_spots.yaml, docs/data/named_spots.md, config/movement_grammar/ball_actions.yaml and 17 more |
| FX-C-07 | The follow-up edits the named-spot pack asks of other files are applied or handed to their owner with a date. | sessions | no: day 4 | manual: The lead reads the follow-up list of docs/data/named_spots.md (item 1 and items 17 to 39) and finds each marked applied, with the commit, or handed over, with the owner and a date. | open | docs/data/named_spots.md, section "follow-up edits outside this page". |
| FX-C-08 | The movement grammar has a lint command and a generated page like the other packs. | sessions | no: before stream D reads the grammar | auto: The generator and the page exist. | open (fail) | missing: tools/specgen/movement/gen_doc.py; missing: docs/data/movement_grammar.md |
| FX-C-09 | Every open question of every pack is a row with an id and a status. | sessions | no: with FX-C-08 | auto: No open_questions list of a pack holds a plain string. | open (fail) | free-text questions without id, owner or status: movement_grammar 65 |
| FX-C-10 | No follow-up of the live-state pack is still unapplied or waiting. | sessions | no: day 3 for the five that change files; the rest with 0.2.0 | auto: No row of follow_ups has a status that starts with "not applied", "waits", "partly", "open" or "allowed". | open (fail) | 15 of 16 rows not done: FU-LS-01, FU-LS-02, FU-LS-03, FU-LS-04, FU-LS-05, FU-LS-06 and 9 more |
| FX-C-11 | The delay of the play-by-play feed and of the stream against real time has been measured at one live game. | sessions | no: the next MSU game that can be watched live | manual: tools/specgen/live_state/measure_real.py is run during one MSU game against an outside clock; the pack records the measured delays and their date. | not started | coord/BOARD.md, row of 11 Nov (allowed). |
| FX-C-12 | No follow-up, requirement text fix or column redefinition of the data platform is still "not applied". | requirements session | no: text fixes with the requirements batch of day 2; the rest when the platform change set is applied (FX-D-07) | auto: No row of the three lists has a status that starts with "not applied". | open (fail) | 39 of 39 rows not done: FU-1, FU-2, FU-3, FU-4, FU-5, FU-6 and 33 more |
| FX-C-13 | The gold-v1 labelling plan has had one review loop by a model other than its author. | sessions | no: before P0.9 closes (FX-I-08) | manual: The pack journal of config/gold_v1/core.yaml names the review, its findings and what was fixed; the version is above 0.1.0. | not started | docs/decisions/2026-12-03_freeze_lift.md, acceptance table: "Not reviewed yet". |
| FX-C-14 | The follow-up edits of the gold-v1 plan are applied or handed to their owner. | requirements session | no: with the review loop (FX-C-13) | manual: Each FU row of config/gold_v1/core.yaml carries a status and a date; none is without one. | open | config/gold_v1/core.yaml, follow_ups. |
| FX-C-15 | No step of P0 depends on something only film or MSU staff can settle. | sessions | yes: P0 as a whole | auto: Every row of the waits block names the phase that first needs it, and none is a P0 step. | done (pass) | 14 waiting items, none needed by a P0 step |

### D. Change sets and config drift

Six proposed schema change sets, none applied. One order (the change_sets block). Then every decided value that a config file does not yet hold: one check per value.

27 items, 2 done, 10 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-D-01 | Every schema change set parses and adds columns only to tables that exist or that a change set declares new. | sessions | yes: applying any change set | auto: The six files of the change_sets block load, and each target table is in schema/tables or in a new_tables block. | open (fail) | schema/tables_proposed_changes.yaml: columns for tables that do not exist: player_card_template |
| FX-D-02 | No column is proposed by two change sets. | sessions | yes: applying the second of any two change sets that share a column | auto: No (table, column) pair appears twice across the six files. | open (fail) | 4 proposed twice with different types: possessions.frontcourt_entry_s, possessions.garbage_time_ctg_adapted, possessions.garbage_time_wp and 1 more |
| FX-D-03 | No proposed column is relative to one team (msu or opponent in its name). | sessions | yes: applying schema/tables_proposed_changes.yaml and schema/live_state_changes.yaml | auto: No proposed column name holds msu, opp or opponent as a word part. | open (fail) | 6 proposed columns are relative to one team: state_second.largest_lead_msu, state_second.largest_lead_opp, state_second.secs_since_fg_msu and 3 more |
| FX-D-04 | It is decided in one place whether record-time columns (known_at_utc, confirmed_at_utc, known_video_ms, state_version) are stored in content tables. | sessions | yes: applying schema/live_state_changes.yaml (FX-D-08) | manual: The lead decides; schema/live_state_changes.yaml and config/data_platform.yaml then say the same thing and neither lists it as open. | open | schema/platform_changes.yaml follow-up FU-11; config/data_platform.yaml rule X-6. |
| FX-D-05 | schema/named_spots_changes.yaml is written against the current named-spot pack. | sessions | yes: applying the first change set (FX-D-06) | manual: The file names the pack version it was written against, and that version is the one of config/named_spots.yaml. The lead compares the label lists. | not started | schema/named_spots_changes.yaml (version 0.1.0 of 2026-10-20); config/named_spots.yaml. |
| FX-D-06 | schema/named_spots_changes.yaml is applied: every column and table it proposes is in schema/tables. | sessions | no: order 1; before stream B stores a position row | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 26 of 26 columns and 1 of 1 new tables missing from schema/tables (27 in all) |
| FX-D-07 | schema/platform_changes.yaml is applied. | sessions | no: order 2; before stream E stores a row | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 22 of 22 columns and 15 of 15 new tables missing from schema/tables (37 in all) |
| FX-D-08 | schema/live_state_changes.yaml is applied. | sessions | no: order 3; as stream E reaches the state tables | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 74 of 74 columns and 1 of 1 new tables missing from schema/tables (75 in all) |
| FX-D-09 | schema/views_changes.yaml is applied. | sessions | no: order 4; when the views round closes | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 22 of 22 columns and 12 of 12 new tables missing from schema/tables (34 in all) |
| FX-D-10 | schema/tables_proposed_changes.yaml (the column set of 18 Oct) is applied. | sessions | no: order 5; after its overlaps with the sets above are removed | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 184 of 184 columns and 3 of 3 new tables missing from schema/tables (187 in all) |
| FX-D-11 | schema/identity_changes.yaml is applied. | sessions | no: order 6; before stream C stores an identity row | auto: Each proposed column is in the spec of its table; each new table has a spec. | open (fail) | not applied: 16 of 16 columns and 7 of 7 new tables missing from schema/tables (23 in all) |
| FX-D-12 | The edits that three packs queue on config/state_machine.yaml and on the K09 fold have had one owner pass. | sessions | yes: the first commit of the production state fold (stream E) | auto: No row of the two lists has a status that starts with "not applied". | open (fail) | 17 of 17 rows not done: SP-1, SP-2, SP-3, SP-4, SP-5, SP-6 and 11 more |
| FX-D-13 | One file lists the tables of the first build, and every table on it is declared. | sessions | yes: the first schema commit of stream E and P0.8 (FX-I-07) | auto: schema/first_build.yaml exists with a tables list, and each name is in schema/tables or in a new_tables block. | open (fail) | schema/first_build.yaml does not exist |
| FX-D-14 | The ten possession-start and mismatch tables the requirements session asked for on 19 and 20 Oct are in a schema file. | sessions | no: before P3 templates are written | auto: Each name is in schema/tables or in a new_tables block of a change set. | open (fail) | 10 of 10 in no schema file: possession_starts, start_snapshots, first_actions, side_flow and 6 more |
| FX-D-15 | schema/global_metadata.yaml stamps home and away, not MSU and opponent. | sessions | yes: the first stored row of any stream | auto: The file holds score_home and score_away and none of the MSU-relative names. | open (fail) | schema/global_metadata.yaml: lacks 'score_home', schema/global_metadata.yaml: lacks 'score_away', schema/global_metadata.yaml: still holds 'score_msu' (1x) and 4 more |
| FX-D-16 | config/invariants.yaml holds the speed and acceleration limits of decision K01 with their windows. | sessions | no: day 2; before stream B checks track speeds | auto: constants.physics holds 10 and 9.0 m/s, 12 m/s2 and the windows 0.3 s and 0.5 s. | open (fail) | constants.physics lacks the decided values [9.0, 0.3, 0.5] |
| FX-D-17 | config/invariants.yaml lists as many shot-clock reset causes as the vocabulary (decision K18). | sessions | no: day 2; before the state fold checks chances | auto: Rows of shot_clock_reset_table equal count_causes of config/vocab/shot_clock_resets.yaml. | open (fail) | shot_clock_reset_table has 33 rows; config/vocab/shot_clock_resets.yaml says 41 |
| FX-D-18 | config/invariants.yaml holds no restricted-area radius other than the edge-correct 1.270 m (decisions K25 and E2). | sessions | no: day 2 | auto: constants.restricted_area_radius_m is 1.270 or the key is gone. | open (fail) | constants.restricted_area_radius_m = 1.22; decided 1.27 |
| FX-D-19 | config/invariants.yaml uses no old-style invariant id (decision K29). | sessions | no: day 3 | auto: The string new-IV- does not occur. | open (fail) | config/invariants.yaml: still holds 'new-IV-' (34x) |
| FX-D-20 | The foul-trouble rule in config/invariants.yaml covers the last 300 s of the first half with 3 fouls (decision 13 of 3 Dec). | sessions | no: day 2 | auto: constants.foul_trouble has an entry with fouls 3 and the 300 s bound. | open (fail) | constants.foul_trouble has no entry with {'fouls': 3, 'any_value': 300} |
| FX-D-21 | No view reads "live" as a value of pass (decision 14 of 3 Dec). | sessions | no: with the views round | auto: No pass list in config/views holds the value live. | done (pass) | 4 file(s) as required |
| FX-D-22 | The ontology no longer holds the public-betting-share leaf (decision D25). | sessions | no: day 3 | auto: The leaf name does not occur. | open (fail) | config/game_ontology.yaml: still holds 'Public betting share' (2x) |
| FX-D-23 | The counts block of config/metrics.yaml equals what the file holds. | sessions | no: day 3 | auto: Each count the block states (metrics, categories, per category, per data tier, per computable-now, per direction, per verified, per depth) equals the count of entries. | open (fail) | counts block differs from the file in: categories, by_data_tier, by_computable_now, by_direction, by_verified |
| FX-D-24 | The appearance-card table holds no protective-equipment column (owner decision 5 of 11 Nov). | sessions | yes: identity code that reads appearance cards (stream C) | auto: The columns sleeves, leg_sleeves, tape and protective_equipment are gone from the spec. | open (fail) | columns still has ['sleeves', 'leg_sleeves', 'tape'] |
| FX-D-25 | No change set proposes a table "fakes" (decision D29: fakes are event rows). | sessions | no: before order 5 is applied (FX-D-10) | auto: The new_tables list of the 18 Oct set has no entry fakes. | open (fail) | schema/tables_proposed_changes.yaml: 1 matches of a forbidden pattern |
| FX-D-26 | One held-out split by game exists: a private register whose hash, date and counts are recorded in results/product/split.json (decision D19, rule E-SPLIT-1). | sessions | yes: any fit or tuning on game data, including the bake-offs of stream B | auto: results/product/split.json records a SHA-256 and the private register has that hash. On a machine without the private store only the record is looked at, and the item stays open. | done (pass) | the private file has the hash recorded in results/product/split.json |
| FX-D-27 | docs/build/MISSION.md and docs/build/ARCHITECTURE.md both name the one split by game, rule E-SPLIT-1. | sessions | yes: the first bake-off or fit that reads a game (stream B) | auto: Both pages name rule E-SPLIT-1. Then the owners of streams B and E read section 4.1 of the architecture page once: its training games lie in the development set of that rule and its holdout games in the held-out set. | open (fail) | docs/build/MISSION.md: lacks 'E-SPLIT-1'; docs/build/ARCHITECTURE.md: lacks 'E-SPLIT-1' |

The order in which the change sets are applied:

| Order | Change set | Pack | Note |
|---|---|---|---|
| 1 | `schema/named_spots_changes.yaml` | named spots | First. Must be rewritten against pack 0.3.4 before it is applied (FX-D-05). |
| 2 | `schema/platform_changes.yaml` | data platform | Holds the home / away renames that four packs and the metric registry read. Every later set is written in the new names. |
| 3 | `schema/live_state_changes.yaml` | live state | After the renames. The record-time columns wait for FX-D-04. |
| 4 | `schema/views_changes.yaml` | views | Reads the new names already. |
| 5 | `schema/tables_proposed_changes.yaml` | none | The column set of 18 Oct. Last, because parts of it are overtaken by the sets above (FX-D-02, FX-D-03). |
| 6 | `schema/identity_changes.yaml` | identity | Not named in decision 10. Proposed here: after identity 0.3.0 has its acceptance line (FX-C-05). |

### E. Data, rights and privacy

The register covers what is already in use. Terms flags are closed or accepted by name. What only Aldemir or MSU staff can provide is listed once.

14 items, 0 done, 4 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-E-01 | LICENSES.md has a row for every third-party library the code imports. | sessions | yes: P0.7 (FX-I-06) | auto: Each third-party module imported under src/, tools/ or tests/ is named in LICENSES.md. | open (fail) | no row for: duckdb, numpy, opencv-python, pandas, pillow, pytest, pyyaml, scipy, torch, transformers |
| FX-E-02 | LICENSES.md has a row for every data source already pulled or named in the configs. | sessions | yes: P0.5 and P0.7 (FX-I-05, FX-I-06) | auto: Each name occurs in LICENSES.md. | open (fail) | no row for: CollegeBasketballData, KenPom, Torvik, ESPN |
| FX-E-03 | The CBBD key in use never appeared in a chat: Aldemir made it and put it into the keychain himself, and the Parse key is dropped. | Aldemir | no: when he chooses (he said "later" on 3 Dec; the decision page asks once more on 4 Dec); before a second machine needs the key | manual: He says "rotated" with the date, after adding the new key to the keychain himself. No session sees or types a key. | open | docs/decisions/2026-12-03_freeze_lift.md, row 11 and section "Still only yours". |
| FX-E-04 | No tracked code rebuilds the game registry from ESPN. | sessions | yes: P0.2 (FX-I-03) | auto: src/msu_alpha/data/espn_registry.py is gone. | open (fail) | still there: src/msu_alpha/data/espn_registry.py |
| FX-E-05 | Every model weight, dataset and download tool used on video has a register row before its first result is committed. | sessions | yes: committing a bake-off result (stream B) | manual: The owner of stream B lists what the bake-off loads; each has a row in LICENSES.md with licence and source. The lead reads the list against the register. | open | docs/build/MISSION.md, architecture rules; LICENSES.md. |
| FX-E-06 | Aldemir's labels are exported from every browser where he labelled and have a second copy. | Aldemir | no: day 1, before anything else touches the review tool | manual: He presses Export in each address he used for the review pages. The lead copies the label files to the labels folder on Drive and reports the file count on both sides. | open | Inventory of 3 Dec, row P06 (private work folder). |
| FX-E-07 | The raw video has a second copy. | Aldemir | no: first week | manual: He names where the second copy is and the lead reports the file count on both sides. If he says "one copy is accepted" instead, FX-J-08 is done and this item becomes not applicable. | open | Inventory of 3 Dec, row P02. |
| FX-E-08 | The licensed pulls, the private pipeline scripts and the working copy of the requirements each have a second copy. | sessions | no: day 2 | manual: The lead reports, per folder, where the second copy is and its date. | open | Inventory of 3 Dec, rows P05, P08 and P10. |
| FX-E-09 | Two or three games of this season are recorded at 1080p and 59.94 frames a second. | Aldemir | no: before the identity gold set (M2); the first set is built on the 720p pool and says so | manual: The intake check of each recording reports 1080p and 59.94 fps. | not started | docs/decisions/2026-12-03_freeze_lift.md, "Still only yours". |
| FX-E-10 | The 2025-26 NCAA rules book is in the private store. | Aldemir | no: before P0.1 covers the 2025-26 games (FX-I-02) | manual: He downloads the book into the private rules folder; the lead confirms the file is there and is not tracked (FX-H-02). | open | docs/requirements_review/decisions_d01_d45_ab.md (D32). |
| FX-E-11 | MSU staff have provided ShotTracker player ids, their words for court areas and coverages, and have agreed the recording standard. | MSU staff | no: when staff answer; no step of P0 needs it (FX-C-15) | manual: Aldemir reports what staff sent. Each waits row owned by msu_staff is then closed in its pack. | open | coord/BOARD.md, row of 11 Nov; the waits block, rows W-10 to W-13. |
| FX-E-12 | The permission requests (Sports-Reference, Massey) and the CBBD data report are sent, or dropped with a date. | Aldemir | no: first week | manual: He says sent (with the date) or dropped; the lead writes it into LICENSES.md. | open | docs/requirements_review/decisions_d01_d45_ab.md (D43, E3). |
| FX-E-13 | It is accepted by name, or fixed, that the environments the streams run in exist only in the private store, with versions written nowhere. | sessions | no: day 2, with FX-F-02 | manual: The lead writes the package versions of each private environment into the lock file (FX-F-02), or records that each was rebuilt from the lock file and the suite gave the same counts. | open | Inventory of 3 Dec, row E04. On 4 Dec the private store holds four environments (test, markets, product, vision); pyproject.toml names one extra. |
| FX-E-14 | The written permission from Polymarket is saved in the private folder, next to the one from Kalshi. | Aldemir | no: day 1, in the sitting | auto: The file is in the private store and is no longer the placeholder that asks him to save the message. Only that marker is looked for; the content is never printed. | open (fail) | markets/permissions/polymarket_2026-12-04.txt is still a placeholder |

### F. Environment and reproducibility

A fresh clone, one recipe, one command. Today the only working environment is a private folder with versions written nowhere.

11 items, 0 done, 5 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-F-01 | pyproject.toml declares every third-party package imported under src/, tools/ and tests/. | sessions | yes: a reproducible environment (FX-F-03) and the green suite (FX-F-05) | auto: A static scan of every import; each third-party module maps to a package named in pyproject.toml (dependencies, extras or groups). | open (fail) | imported but not declared in pyproject.toml: PIL, cv2, torch, transformers |
| FX-F-02 | The lock file is tracked and locks every declared package. | sessions | yes: a reproducible environment (FX-F-03) | auto: uv.lock is tracked and names every package pyproject.toml declares. | open (fail) | declared but not locked: duckdb, numpy, pandas, pyarrow, scipy |
| FX-F-03 | The recipe in the README builds a working environment from the lock file on a clean checkout. | sessions | yes: a second machine or a cloud session running the tests | manual: A session clones the repo into an empty folder, follows the README word for word, and the suite is collected. It reports the commands and the count. | not started | README.md, section "Run the tests". |
| FX-F-04 | No test imports, by bare name, a tool module that exists in several tool folders on the import path. | sessions | yes: the green suite (FX-F-05) | auto: A static scan: folders put on sys.path by tests and tools, file names that occur in two of them, and tests that import such a name. | open (fail) | tests import by bare name modules that exist in several tool folders on sys.path: gen_doc, harness |
| FX-F-05 | The whole test suite collects and passes in one command, and the run is no older than seven days. | sessions | yes: any refactor of freeze code and the first promotion of a seed | auto: Reads results/freeze_exit/tests.json, written only by check.py --run-tests: whole suite, exit 0, no failure, no error. | open (fail) | no result file: run check.py --run-tests (results/freeze_exit/tests.json) |
| FX-F-06 | A check runs on every commit or push (a git hook or CI). | sessions | no: day 1; before any collector or keyed call | auto: A workflow file, a pre-commit config or a hook script exists. | open (fail) | none of: .github/workflows/\*.yml, .github/workflows/\*.yaml, .pre-commit-config.yaml, tools/hooks/pre-commit |
| FX-F-07 | The Python version is pinned. | sessions | no: day 2, with FX-F-02 | auto: A .python-version file exists. | open (fail) | missing: .python-version |
| FX-F-08 | The disk that holds the repo has at least 15 GB free. | Aldemir | no: checked on every run | auto: Free space on the volume of the repo. | open (fail) | 11 GB free; 15 GB wanted |
| FX-F-09 | DuckDB is installed in the environment that runs the checks. | sessions | no: day 3, after FX-B-09 | auto: The module can be found. | open (fail) | duckdb is not installed in the environment that ran this check |
| FX-F-10 | No public tool imports a module that lives only in the private store. | sessions | no: day 4 | auto: None of the modules named in private_modules is imported under src/, tools/ or tests/. | open (fail) | build_msu in tools/specgen/live_state/harness.py |
| FX-F-11 | No test names a dated private folder. | sessions | no: day 3 | auto: No test file holds a folder name with a date in it; the one pointer lives in a config. | open (fail) | tests/identity/test_identity_spec.py: 2 matches of a forbidden pattern, tests/live_state/test_live_state_spec.py: 1 matches of a forbidden pattern |

### G. Evidence harnesses

Per tool: delete, keep as oracle, or promote. The classes, the rule for promotion and the proposal per folder are in the harnesses block.

6 items, 2 done, 0 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-G-01 | Every tool file has a class in the harnesses block. | sessions | yes: the first promotion of a seed | auto: Each .py file under tools/ falls under a folder of the block and its class is one of the eight. | done (pass) | all 83 tool files have a class |
| FX-G-02 | Nothing under src/ imports from tools/. | sessions | yes: every commit to src/ | auto: A static scan of src/ for imports of tool modules and for sys.path lines that name tools. | done (pass) | nothing under src/ imports from tools/ |
| FX-G-03 | tools/state/README.md states the rule of 3 Dec: the harness is removed when the production fold reproduces its results on the 37 games. | sessions | no: day 1 (two lines of text). Until then decision 12 holds: nobody deletes tools/state. | auto: The README names the new rule and no longer the old one. | open (fail) | tools/state/README.md: lacks 'reproduces', tools/state/README.md: still holds 'remove it before production' (1x) |
| FX-G-04 | No tool reads from a session temp folder. | sessions | no: day 3: delete the retired folders or mark each file retired and remove the path | auto: No .py file under tools/ names a system temp folder. | open (fail) | 3 tools read a session temp folder: tools/specgen/ontology/validate.py, tools/specgen/synthesis/build.py, tools/specgen/synthesis/parse.py |
| FX-G-05 | Every test that reads the private store skips cleanly on a machine without it. | sessions | no: with the first green run (FX-F-05) | manual: A session runs the suite once with MSU_ALPHA_PRIVATE set to an empty folder and reports skipped and failed counts; failed is 0. | not started | Inventory of 3 Dec, row E09. |
| FX-G-06 | The data dictionary pages are rebuilt from schema/tables, or marked as dated records. | sessions | no: day 4 | manual: Each docs/data/dictionary_\*.md either names the commit of schema/tables it was built from, or says in its first line that it is a record of its date. | not started | Inventory of 3 Dec, row GEN-09. |

The rule: Decision 9 of 3 Dec: code written under the freeze is evidence, an oracle or a seed. Promotion rule: a tool becomes a seed only when (1) its pack names it as the reference for a stored output, (2) it moves into src/ with its tests in one commit and the tests pass against the moved copy, (3) the copy under tools/ is deleted in that commit, and (4) the pack's journal records the move. src/ never imports from tools/ (FX-G-02).

| Class | Meaning |
|---|---|
| evidence | Proof for a requirement or a decision. Deleted once production reproduces its result; the pack says which result. |
| retired | A one-off generator whose inputs are gone. Its outputs stay as dated records. Deleted, or kept with a first line that says retired. |
| oracle | Reference code the production code is tested against. Stays under tools/, never imported by src/. |
| seed | Becomes production code by the promotion rule. |
| generator | Writes a generated page or picture from a pack. Stays under tools/. |
| check | A lint or checker. Stays under tools/ and becomes a step of the one-command check. |
| tool | An operating tool used in the build (measuring, sampling). Stays under tools/ with its tests. |
| stream | Tooling of a running build stream. Its owner decides; not freeze code. |

The proposal per folder:

| Folder | Class | Note | Files with a class of their own |
|---|---|---|---|
| `tools/state` | evidence | K09 fold harness. Deleted with tests/state in one commit when the production fold reproduces its results on the 37 games (decision 12). Four platform prototypes import it until then. |  |
| `tools/benchmarks` | evidence | K09 storage benchmark, synthetic data. Its numbers are in docs/requirements_review/k09_state_storage_research.md. Delete, unless DuckDB is installed (FX-B-09) and the numbers are to be reproduced. |  |
| `tools/specgen/synthesis` | retired | Wrote docs/requirements_review. Inputs were a session folder that no longer exists. |  |
| `tools/specgen/ontology` | retired | Wrote config/game_ontology.yaml. Same dead inputs; validate.py cannot run. |  |
| `tools/specgen/core_tables` | retired | Wrote schema/tables. Same dead inputs. |  |
| `tools/specgen/state_tables` | retired | Needs a fragment folder that no longer exists. |  |
| `tools/specgen/k09_tables` | retired | One-shot generator of three table specs. Decide with the three folders above. |  |
| `tools/specgen/named_spots` | oracle |  | spotlib.py: seed; check.py: check; gen_doc.py: generator; gen_svg.py: generator; bench.py: evidence |
| `tools/specgen/movement` | oracle | The eight family detectors and mvlib: about 2,440 tests bind to them. The production labeller must pass the same tests. | sportvu.py: evidence; realdata.py: evidence |
| `tools/specgen/identity` | oracle | Classified finally when 0.3.0 closes (the pack is being edited). | harness.py: evidence; sportvu_truth.py: evidence; metrics.py: seed; gen_doc.py: generator |
| `tools/specgen/live_state` | oracle |  | harness.py: evidence; measure_real.py: tool; lslib.py: check; gen_doc.py: generator |
| `tools/specgen/platform` | oracle | fold_all, lineage, pbp_versions: oracles until the production writer passes the same tests; fold_all goes with tools/state. | dplib.py: check; query_layer.py: seed; gen_doc.py: generator |
| `tools/specgen/gold` | oracle |  | sampler.py: tool; gllib.py: check; gen_doc.py: generator |
| `tools/specgen/views` | generator |  | vwlib.py: check |
| `tools/specgen/freeze_exit` | check |  |  |
| `tools/vision` | stream | Stream B (msu-colab). |  |
| `tools/product` | stream | Stream E (the play-by-play product). |  |

### H. Repo hygiene

The repo is public. Nothing private, nothing copyrighted, nothing stale on the first page a visitor reads.

10 items, 3 done, 1 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-H-01 | No tracked file holds the key or the id of a private recording. | sessions | yes: every push | auto: Every tracked text file against the public key shape and, when the private store is present, the private key list. Only file names and counts are reported. | done (pass) | 0 of 535 tracked files match |
| FX-H-02 | No video, model weight, data file or rule document is tracked. | sessions | yes: every push | auto: No tracked path matches a forbidden pattern. | done (pass) | no tracked file matches 17 forbidden patterns |
| FX-H-03 | No tracked file holds a string shaped like a key or a token. | sessions | yes: every push | auto: Every tracked text file against three key and token patterns. | done (pass) | 0 of 535 tracked files match |
| FX-H-04 | No tracked file holds an absolute path of a local machine. | sessions | no: day 2 | auto: Every tracked text file against home-folder and temp-folder path patterns. | open (fail) | 15 of 535 tracked files match: config/movement_grammar/ball_actions.yaml, config/movement_grammar/bigs.yaml, config/movement_grammar/cuts.yaml, config/movement_grammar/screens.yaml and 11 more |
| FX-H-05 | .gitignore keeps out web video, captions, secret files and text extracted from the rule books. | sessions | yes: video work inside the repo folder (stream B) | auto: Each sample path is matched by a pattern of .gitignore. | open (fail) | .gitignore would let these in: clip.webm, captions.vtt, .env, key.pem, docs/rules/rules_book.txt |
| FX-H-06 | The working tree is clean. | sessions | no: at the end of every session | auto: git status --porcelain prints nothing. | open (fail) | 13 modified and 14 untracked paths |
| FX-H-07 | The README states the current phase, points at the build mission and gives a test command that works. | sessions | no: day 1 | auto: The README names docs/build/MISSION.md and holds neither stale line. | open (fail) | README.md: lacks 'docs/build/MISSION.md', README.md: still holds 'requirements and research phase' (1x), README.md: still holds 'uv run --with pytest --with pyyaml pytest' (1x) |
| FX-H-08 | The header of coord/BOARD.md states the current state. | sessions | no: day 1 | auto: The header holds neither stale line. | open (fail) | coord/BOARD.md: still holds 'Build freeze ACTIVE' (1x), coord/BOARD.md: still holds 'live doc rev 66' (1x) |
| FX-H-09 | No task file is paused. | sessions | no: day 1 | auto: No file under coord/tasks has status paused. | open (fail) | coord/tasks/002-team-clustering.md: still holds 'status: paused' (1x) |
| FX-H-10 | data/README.md describes the Drive layout as it is. | sessions | no: day 2; before P0.8 (FX-I-07) | manual: The lead lists the top two levels of the Drive folder and compares them with the README; they agree. | open | Inventory of 3 Dec, rows ST-16 and P16. |

### I. The first week after exit

The ten steps of P0 and the market track, each as a first task with what it needs from this list. The protocol edits of the lift are done (FX-A-02).

12 items, 2 done, 0 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-I-01 | One file names every build stream with one owner and its paths. | sessions | yes: any second session starting work | auto: docs/build/MISSION.md holds the workstream table. | done (pass) | 1 file(s) as required |
| FX-I-02 | P0.1 Rules: every value of the rules config cites a rule number, and Aldemir has marked it verified. | Aldemir | no: days 2 and 3 | manual: The lead shows him the list of values with their citations (config/vocab/rules_edition.yaml); he marks it verified. Done-when of P0.1. | not started | Live document, phase gates, step P0.1. |
| FX-I-03 | P0.2 Registry: the game registry is built from CBBD and carries the columns of decision D15. | sessions | no: days 1 to 3; the CBBD key is in the keychain since 4 Dec | auto: registry/games.csv has the column cbbd_game_id and the README no longer tells the reader to run the ESPN collector. Then R-FD-01, R-FD-02 and R-FD-09 pass. | open (fail) | registry/games.csv: lacks 'cbbd_game_id'; registry/README.md: still holds 'espn_registry' (1x) |
| FX-I-04 | P0.3 Rosters: rosters with jersey-number history exist for MSU and every opponent with footage. | sessions | no: days 3 and 4 | manual: R-FD-03 passes: a run record on registry/rosters.csv. | not started | Live document, phase gates, step P0.3. |
| FX-I-05 | P0.5 External data: play-by-play, shot locations, ratings, lines and referee lists are pulled with raw copies and passing data contracts. | sessions | no: days 4 and 5, inside the monthly call budget of the decision page | manual: The R-DQ Shall rows pass on every pulled table: one run record per table. | not started | Live document, phase gates, step P0.5. |
| FX-I-06 | P0.7 Rights: the register is complete and the rights rules are written. | sessions | no: day 2 | manual: R-RG-01 to R-RG-08 pass: the register rows (FX-E-01, FX-E-02), the footage and agreement lines (FX-B-06, FX-B-08), an access audit and a retention list. | not started | Live document, phase gates, step P0.7. |
| FX-I-07 | P0.8 Storage and run records: the Drive layout, the first-build schemas and the run-record format pass a dry run. | sessions | no: days 3 to 5 | manual: R-EN-01, R-EN-07 and R-RR-01 pass on a dry run that writes one run record. | not started | Live document, phase gates, step P0.8. |
| FX-I-08 | P0.9 Gold-v1 protocol: Aldemir has reviewed the labelling guide, the label tool is in the register and the game list is fixed. | Aldemir | no: week 2 | manual: He reads docs/data/gold_v1_guide.md and says reviewed; the guide then has a version without "draft"; LICENSES.md has the tool; the game list excludes the held-out games. | not started | Live document, phase gates, step P0.9. |
| FX-I-09 | P0.10 Vocabulary: every term used in templates is defined in metres, degrees and seconds. | sessions | no: day 5 | manual: R-MD-10 passes: every term of config/vocabulary_map.yaml resolves to an entry of config/named_spots.yaml or a measured definition. | not started | Live document, phase gates, step P0.10. |
| FX-I-10 | P0.4 Player and coach cards v1: every card field is filled or marked "not public", with source and date. | sessions | no: week 2, after the rosters | manual: The R-PC and R-CC Shall rows pass. | not started | Live document, phase gates, step P0.4. |
| FX-I-11 | P0.6 Pre-game card: the frozen pre-game record exists for three upcoming games. | sessions | no: week 2 | manual: R-CX-18 passes on three upcoming games. | not started | Live document, phase gates, step P0.6. |
| FX-I-12 | P0m Markets: the collector has stored rows from at least one source that needs no key. | sessions | no: day 1 (the most time-sensitive item of this list) | auto: A run summary under results/markets_&lt;date>/ counts at least one stored row for Kalshi or Polymarket. The summaries hold counts only; the rows are in the private store. | done (pass) | 5 run summaries; most rows in one run: kalshi 4514, polymarket 3518 |

### J. Risks accepted at exit

What the build starts with, knowingly. Each risk says why it is acceptable and what reopens it. Done means somebody with the right to accept it did, in writing.

10 items, 9 done, 0 blocking and open.

| Item | Statement | Owner | Blocking | Check | Status | Evidence or finding |
|---|---|---|---|---|---|---|
| FX-J-01 | It is accepted that the identity pack was proven on simulated cues over NBA SportVU motion, not on MSU video. | Aldemir | no: accepted on 3 Dec | manual: The acceptance table of the decision page states it in those words. | done | docs/decisions/2026-12-03_freeze_lift.md, acceptance table, row 3. |
| FX-J-02 | The data platform has no failed acceptance row beyond the four accepted on 3 Dec. | sessions | no: checked on every run | auto: The failed acceptance rows of the pack, read at run time, are among the four named. | done (pass) | 4 failed rows, all among the 4 accepted at the exit |
| FX-J-03 | It is accepted that the keys shown in chat stay unrotated for now. | Aldemir | no: accepted on 3 Dec | manual: Row 11 of the decision page says "later" in his words; the section "Still only yours" repeats the ask on 4 Dec. | done | docs/decisions/2026-12-03_freeze_lift.md row 11. |
| FX-J-04 | It is accepted that about 180 pack questions and 66 requirement edits were answered with one "yes to all recommended", unread one by one. | Aldemir | no: accepted on 3 Dec | manual: The decision page quotes his words. | done | docs/decisions/2026-12-03_freeze_lift.md, "Yes to recommended per pack". |
| FX-J-05 | It is accepted that nothing has been validated at 1080p and 59.94 frames a second. | Aldemir | no: accepted on 3 Dec | manual: The decision page says the first identity gold set is built on the 720p pool and says so. | done | docs/decisions/2026-12-03_freeze_lift.md, "Four that still need something from you", item 3. |
| FX-J-06 | It is accepted that everything that depends on MSU staff is excluded for now. | Aldemir | no: accepted on 11 Nov | manual: The board row of 11 Nov records it. | done | coord/BOARD.md, row of 2026-11-11T17:00Z. |
| FX-J-07 | It is accepted that the build runs on one Mac with little free disk and under usage limits that have stopped work four times. | Aldemir | no: accepted on 3 Dec | manual: The operating rules of the mission state it and the rule that answers it. | done | docs/build/MISSION.md, operating rules. |
| FX-J-08 | It is accepted, by name, that the raw video exists in one copy. | Aldemir | no: first week | manual: He says "one copy is accepted", or FX-E-07 is done with a second copy. | open | Inventory of 3 Dec, row P02. Nobody has accepted it yet. |
| FX-J-09 | It is accepted that the labelling plan enters the build unreviewed. | Aldemir | no: accepted on 3 Dec | manual: The acceptance table of the decision page says "Not reviewed yet" for baseline 7. | done | docs/decisions/2026-12-03_freeze_lift.md, acceptance table, row 7. |
| FX-J-10 | It is accepted, by name, that market prices of this season's games played so far were not collected. | Aldemir | no: accepted on 4 Dec | manual: The market-sources table of the decision page says the paid history is off, in his words. | done | docs/decisions/2026-12-03_freeze_lift.md, table "Market sources": paid odds history off, "no budget". |

## 8. The exit sequence

The ordered steps of the exit. Steps 1 to 3 happened on 3 Dec. A step is done when all its items are done; the page generator derives that, nothing is typed here.

| Step | Who | What | Items | State |
|---|---|---|---|---|
| 1 | Aldemir | Says the freeze is lifted. The lead records it at the top of coord/PROTOCOL.md and writes the chat-only exceptions into its history. | 3 of 3 done | done |
| 2 | sessions | The 18 blocking decisions and the acceptance of each baseline are written on one page. | 1 of 1 done | done |
| 3 | sessions | The build mission names the streams, their owners and their paths. | 1 of 1 done | done |
| 4 | sessions | Guards first: .gitignore gaps closed, a hook or CI in place, the three hygiene scans green, the held-out register recorded, and one split by game named on every build page. | 4 of 7 done | open: FX-H-05, FX-F-06, FX-D-27 |
| 5 | Aldemir | One sitting: the two answers that block (SportVU, ESPN), then the short answers of section B, then Export of his labels. The page adds up the minutes. | 0 of 11 done | open: FX-B-03, FX-B-16, FX-B-05, FX-B-06, FX-B-07, FX-B-08, FX-E-14, FX-B-10, FX-B-12, FX-B-14, FX-E-06 |
| 6 | requirements session | One requirements batch: the 66 approved edits, the markers removed, section 39 cleaned. Then the scrubbed export to docs/requirements.md. | 3 of 4 done | open: FX-A-09 |
| 7 | sessions | Environment: dependencies declared, lock file, module names made unique, one green run of the whole suite, the README recipe tried on a clean checkout. | 0 of 5 done | open: FX-F-01, FX-F-02, FX-F-04, FX-F-05, FX-F-03 |
| 8 | sessions | Decisions into files: harness README, task 002, README and board header, the drifted config values, the global metadata, the appearance-card columns. | 0 of 10 done | open: FX-G-03, FX-H-09, FX-H-07, FX-H-08, FX-D-15, FX-D-16, FX-D-17, FX-D-18, FX-D-20, FX-D-24 |
| 9 | sessions | Schema: the registry decision of D13 carried out, the first-build list, the named-spot change set rewritten, overlaps and team-relative columns removed, the record-time question decided, one owner pass on the state machine. | 1 of 8 done | open: FX-D-13, FX-D-05, FX-D-01, FX-D-02, FX-D-03, FX-D-04, FX-D-12 |
| 10 | sessions | Change sets applied in the order of the change_sets block, one commit each, with tests, as the build reaches them. | 0 of 6 done | open: FX-D-06, FX-D-07, FX-D-08, FX-D-09, FX-D-10, FX-D-11 |
| 11 | sessions | Rights: register rows for libraries, sources and models; the ESPN collector removed. | 0 of 4 done | open: FX-E-01, FX-E-02, FX-E-04, FX-E-05 |
| 12 | sessions | Harnesses: every tool classed, retired generators removed or marked. tools/state is deleted only when the production fold reproduces it. | 2 of 3 done | open: FX-G-04 |
| 13 | sessions | Packs in sync: every lint green, every page equal to its generator and at its pack version, the identity and views rounds closed with an acceptance line. | 1 of 5 done | open: FX-C-01, FX-C-02, FX-C-03, FX-C-05 |
| 14 | Aldemir | When he chooses (he said "later"): a CBBD key that never appeared in a chat goes into the keychain by his own hand, and the Parse key is dropped. | 0 of 1 done | open: FX-E-03 |

## 9. The first week

Day 0 is 3 Dec 2026. Days are working sessions, not calendar days. Items by the day they should close.

| When | Open | Done |
|---|---|---|
| Day 1 | FX-H-05, FX-F-06, FX-D-27, FX-E-06, FX-B-03, FX-B-16, FX-B-05, FX-B-06, FX-B-07, FX-B-08, FX-E-14, FX-B-10, FX-B-12, FX-B-14, FX-H-07, FX-H-08, FX-H-09, FX-G-03 | FX-I-12, FX-D-26, FX-B-04, FX-B-09 |
| Day 2 | FX-A-09, FX-F-01, FX-F-02, FX-E-13, FX-F-07, FX-F-04, FX-I-06, FX-E-08, FX-H-04, FX-H-10, FX-D-15, FX-D-16, FX-D-17, FX-D-18, FX-D-20 | FX-A-05, FX-A-04, FX-A-06 |
| Day 3 | FX-F-05, FX-F-03, FX-G-05, FX-I-02, FX-I-03, FX-D-13, FX-D-05, FX-D-01, FX-D-02, FX-D-03, FX-D-04, FX-D-12, FX-D-19, FX-D-22, FX-D-23, FX-C-04, FX-C-10, FX-F-09, FX-F-11, FX-G-04 | none |
| Day 4 | FX-I-04, FX-I-05, FX-C-07, FX-G-06, FX-F-10, FX-D-06, FX-D-24, FX-E-01, FX-E-02, FX-E-04, FX-E-05 | none |
| Day 5 | FX-I-07, FX-I-09, FX-A-10, FX-B-02, FX-C-06, FX-D-07 | none |
| After week 1 | FX-I-08, FX-I-10, FX-I-11, FX-C-13, FX-C-14, FX-C-08, FX-C-09, FX-C-05, FX-C-11, FX-C-12, FX-D-08, FX-D-09, FX-D-10, FX-D-11, FX-D-14, FX-D-25, FX-E-09, FX-E-11, FX-B-11, FX-B-15, FX-A-07 | FX-D-21 |
| Any day (Aldemir) | FX-E-03, FX-E-07, FX-E-10, FX-E-12, FX-J-08 | none |
| Every run | FX-C-01, FX-C-02, FX-C-03, FX-F-08, FX-H-06 | FX-A-08, FX-C-15, FX-J-02 |

## 10. Risks accepted at exit

| Item | Risk | Why it is acceptable | What reopens it | Status |
|---|---|---|---|---|
| FX-J-01 | It is accepted that the identity pack was proven on simulated cues over NBA SportVU motion, not on MSU video. | The pack locks a name only on team and number read twice; milestone M2 tests exactly this on a hand-checked MSU sample before any stat uses a name. | One wrong locked label on the hand-checked sample of M2. | done |
| FX-J-02 | The data platform has no failed acceptance row beyond the four accepted on 3 Dec. | Each of the four is stated in the pack with its cause and an owner question; none is hidden. | A fifth row fails, or the production fold fails one of the four in a new way. | done (pass) |
| FX-J-03 | It is accepted that the keys shown in chat stay unrotated for now. | The key in use sits in the keychain and in no file; its exposure is the chat of 4 Dec. It is a read-only data key: misuse can use up the monthly call allowance and change nothing. | Use he does not recognise on the provider's usage page, or the key copied to a second machine before FX-E-03 is done. | done |
| FX-J-04 | It is accepted that about 180 pack questions and 66 requirement edits were answered with one "yes to all recommended", unread one by one. | Each answer stays visible in its pack with the date, and "change N" overrules any of them. | An accepted answer changes a number or a screen he sees: it is shown to him at the next check-in. | done |
| FX-J-05 | It is accepted that nothing has been validated at 1080p and 59.94 frames a second. | The packs state limits in seconds and metres since the audit; the first results are labelled with the recording quality. | The first 1080p, 59.94 recording is processed. | done |
| FX-J-06 | It is accepted that everything that depends on MSU staff is excluded for now. | No P0 step needs staff (FX-C-15); parameters stand in until they answer. | Staff answer, or the product gate P8 is reached. | done |
| FX-J-07 | It is accepted that the build runs on one Mac with little free disk and under usage limits that have stopped work four times. | Every job must be resumable from the repo and the private work folder; heavy runs go to a cloud GPU. | A job that cannot be resumed after a stop. | done |
| FX-J-08 | It is accepted, by name, that the raw video exists in one copy. | Not yet argued. If accepted: Drive keeps deleted files for 30 days, and most games can be recorded again from the archive while the season pass lasts. | A sync error, a quota notice, or the end of the season pass. | open |
| FX-J-09 | It is accepted that the labelling plan enters the build unreviewed. | No label is made from it before P0.9, and P0.9 needs his review of the guide (FX-I-08). | P0.9 starts, or a label is made by the plan before the review loop (FX-C-13). | done |
| FX-J-10 | It is accepted, by name, that market prices of this season's games played so far were not collected. | He set the budget. The value milestone M5 compares with markets from the day collection starts, and says so. | M5 planning, or a paid history becomes affordable. | done |

## 11. What this list leaves out

| Left out | Why |
|---|---|
| About 180 open questions of the packs, one row each | Answered by "yes to all recommended" on 3 Dec. One item reads their state from the packs (FX-B-02). |
| The 81 per-file rows of tool classes | Folded into the harnesses block: a class per folder, exceptions per file. |
| Decisions K01 to K29 and D01 to D45 that are applied and not drifted (about 55 rows) | Nothing to do. Only drifted values have an item, one each. |
| Goal 9, the movement fingerprint | No longer parked: it is stream D of the mission and has its own milestone (M6). Not part of the exit. |
| A standing push rule | Settled by coord/PROTOCOL.md after the lift: stage own paths, push at once. |
| The one-time page fetch, a monthly cap for the outside consultant, the "trapezoid of excellence" | Each has a standing answer (no, later) and nothing in P0 reads it. |
| Terms of Kalshi and Polymarket | Decided on 4 Dec: on, public market data only, by written permission. What is left is one item (FX-E-14). |
| A public file registry/holdout_games.csv | The first version of this list asked for it. The mission and the gold plan (question OQ-GL-17) keep the held-out list private; the repo holds its hash and counts (FX-D-26). |
| One load-coverage threshold (K13), pulled-player window (K21), the 206 cm rule (D28) | Metric-registry values that no P0 step reads. They belong to the registry owner's next pass. |
| Old spot labels in src/msu_alpha/geometry.py, stale "proposal" texts in the vocabulary files, the inbox numbering collision, ignored local clutter | Cosmetic. Fixed when the file is next touched. |
| Intake records for the 34 other recordings; notebook pins; copyleft and patent review | Entry conditions of P1 or later, not of the exit. |
| acceptance_tests.yaml covering the 518 ids of 18 Oct only | A record of its date. The live rows carry their own acceptance text. |

## 12. Journal

**2026-12-03, version 0.1.0, lead session (checklist agent).** First version. Written from three inventories of 3 Dec (decisions 289 rows, repo 146, environment 163), the phase-gates section of the live requirements, the protocol, the board, the decision page and the mission. The freeze was lifted the same day, before this list existed, so the list is framed as what the exit still owes; "blocking" names the build step an item blocks. 130 items in ten sections. Auto statuses are written by check.py. Corrections to the brief, found by reading the repo: the lag window and foul trouble already follow K02 and K10 in config/invariants.yaml; uv.lock and docs/research are tracked; there is a sixth change set (identity); the live copy is revision 759 with about 850 ids. The file name check.py is also used by the named-spot tools, so this tool is never put on the import path (it loads its helper by file path). The repo moved while this was written: the live document reached revision 902 and its public copy was committed, the market sources were decided on 4 Dec, and pyproject.toml gained an extra. The items follow that state; the checker reads it again on every run.

**2026-12-04, version 0.1.0, lead session (doc agent).** The page generator and a skeptic review, before the first publication. Not blocking any more: the key rotation (FX-E-03; CBBD was turned on with a key in the keychain on 4 Dec), the intake log (FX-B-05; nothing new of that kind enters the repo meanwhile), the Polymarket message (FX-E-14; the source collects on his recorded statement) and the harness README (FX-G-03; two lines of text). Not his decision any more: the registry source (FX-B-04; D13 decided it on 19 Oct) and DuckDB (FX-B-09; chosen in the data platform and declared). Corrected: FX-D-26 asked for a public list of held-out games; the mission and the gold plan keep that list private, and stream E drew and hashed it on 4 Dec, so the item now checks the hash. New: FX-D-27, because two pages draw two different splits by game. Now checked by the machine: FX-B-04, FX-B-09, FX-D-26, FX-E-14, FX-I-12 (three new checks: private_files, private_hash, run_rows). FX-E-07 and FX-J-08 asked the same question twice; it is asked once. Items that cost Aldemir time carry the line the page shows him (ask). His blocking list went from seven items to two.

## Commands

- check: `python tools/specgen/freeze_exit/check.py`
- fill statuses: `python tools/specgen/freeze_exit/check.py --write --json`
- page: `python tools/specgen/freeze_exit/gen_doc.py` (always after fill_statuses, because the page prints the last run)
- suite: `python tools/specgen/freeze_exit/check.py --run-tests`
