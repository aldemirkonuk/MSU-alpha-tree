# Data platform: the four priority items as requirements

Baseline 6 of 8. Pack version {{VERSION}} of {{DATE}}; prototypes run {{RUN_DATE}}; page of {{DOC_DATE}}. Status: {{STATUS}}

This page is generated from `config/data_platform.yaml`, `schema/platform_changes.yaml` and `results/platform_test/*.json` by `tools/specgen/platform/gen_doc.py` (prose from `tools/specgen/platform/doc_template.md`). Do not edit it by hand.

## 0. What this page is

{{SCOPE}}

- **For a short check-in:** read sections 1 and 2, then the questions in section 9. Everything else is the reference behind them.
- **For the requirements session:** the rows of sections 4.1, 5.1, 6.1 and 7.1 are in the format of the live requirements, ready to paste. The same rows are in `coord/requirements_inbox/013-data-platform-four-items.md`.
- **Nothing is built.** The build freeze holds: no file in `src/` was touched. The four prototypes are reference code under `tools/specgen/platform/` that proves the rows on the {{N_GAMES}} games of play-by-play we hold.
- **Nothing is applied.** Every schema change, every change to the state machine and every edit to a live requirement row is a proposal (section 10).
- **Numbers.** Every number on this page is read from the pack or from a results file. A number is either measured (it names its results file) or assumed (it says why and what will replace it); section 8 lists which is which.
- **Games** are named by codes P01 to P37. No team name, no game id of a source and no play text is in this repo.

Contents: [1. The four items](#1-the-four-items-in-one-table) · [2. How the four fit together](#2-how-the-four-fit-together) · [3. Shared rules](#3-rules-shared-by-all-four-items) · [4. Team-neutral storage](#4-item-1-team-neutral-storage) · [5. Query layer](#5-item-2-one-sql-query-layer-by-metric-id) · [6. Row lineage](#6-item-3-row-lineage) · [7. Corrections](#7-item-4-play-by-play-corrections) · [8. Measured and assumed](#8-what-is-measured-and-what-is-assumed) · [9. Open questions](#9-open-questions-for-aldemir) · [10. Follow-up edits](#10-follow-up-edits-outside-this-page) · [11. Journal](#11-journal)

## 1. The four items in one table

{{FOUR_ITEMS}}

{{N_REQ}} requirement rows and {{N_ACC}} acceptance rows: {{N_MET}} met, {{N_FAILED}} failed and kept as failed, {{N_NYT}} not yet testable. {{N_QUESTIONS}} open questions, each with a recommended answer (section 9).

{{ACCEPTANCE_SUMMARY}}

## 2. How the four fit together

The four items are one pipeline seen from four sides. Item 4 says what a pull and a version are. Item 1 says how the fold stores what it reads. Item 2 says how a stored row becomes a number someone asks for. Item 3 says how that number finds its way back to the bytes of the pull. One id scheme, one vocabulary and one lake layout hold them together (section 3).

{{FIT}}

## 3. Rules shared by all four items

{{SHARED}}

## 4. Item 1. Team-neutral storage

{{ITEM_1}}

## 5. Item 2. One SQL query layer by metric id

{{ITEM_2}}

## 6. Item 3. Row lineage

{{ITEM_3}}

## 7. Item 4. Play-by-play corrections

{{ITEM_4}}

## 8. What is measured and what is assumed

{{MEASURED}}

## 9. Open questions for Aldemir

{{QUESTIONS}}

## 10. Follow-up edits outside this page

{{FOLLOW_UPS}}

## 11. Journal

Files of this baseline:

{{FILES}}

{{JOURNAL}}
