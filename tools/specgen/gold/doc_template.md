# Gold-v1 labelling plan

Date: {{DATE}}. Version {{VERSION}}. Status: {{STATUS}}

This page is generated from `config/gold_v1/*.yaml` and `results/gold_test/*.json` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/doc_template.md`). Do not edit it by hand. Its sister page is the labelling guide, `docs/data/gold_v1_guide.md`.

## 0. What this page is

{{SCOPE}}

Asked by: {{ASK}}

The rule of the plan: {{THE_RULE}}

How to read it. Sections 1 and 2 are the check-in: the totals, what the first ten hours buy, the order and the games. Section 17 holds the questions, with the state of each (answered, with the date; answered with a to-do; or open) and the to-dos, and section 18 the edits the plan asks of other documents. Everything between is reference: the statistics (4), the table that ties every test to its labels (5), the sets one by one (6 to 8, in short; the full records are in `docs/data/gold_v1_sets.md`), quality control (9), protocol and tools (10), the freeze (11), truth that replaces labels (12), the budget (13), the cut list (14), what the real pool showed (15) and the acceptance of the pack itself (16).

Games appear by code only (G01 to G17 are the games of gold-v1, G18 to G24 the interim games that hold gold v0, G25 to G36 the development pool as drawn; G37 and G38 are the two 59.94 fps recordings added on 11 Dec 2026: G37 is held out and shows the game G05, G38 is a training game of the development pool). Units are seconds, metres, frames and hours of Aldemir's active time.

Terms:

{{TERMS}}

Every number says where it comes from. An evidence text starts with one of these tags:

{{EVIDENCE_TAGS}}

## 1. The plan in one screen

{{ONE_SCREEN}}

### What the first ten hours buy

{{FIRST_HOURS}}

### The order, and what each step unlocks

{{ORDER}}

### The build: layers, milestones, tiers and the build rule

{{BUILD}}

## 2. The games

{{GAMES}}

## 3. Principles

{{PRINCIPLES}}

## 4. Statistics in plain words

A test on labels gives a share, for example 96 % of boxes found. The true share of the system is not known; the labels only bound it. Four ideas carry every number of this plan.

- **Lower bound.** From the labels we compute the share the system reaches at least, with 95 % confidence. More labels pull this bound closer to the observed share.
- **Tolerance.** A gate passes when the lower bound is at or above the target minus a stated tolerance. Without a tolerance a system that is exactly as good as the target would fail almost every time, because a bound always sits below the observed share.
- **Clusters.** Labels that share a cause of error are not independent: ten players in one frame, two screens of one possession, every frame of one clip. Such labels count for less than their number. The design effect says by how much, and labels divided by the design effect is the effective n. Every sample size here is an effective n first and a label count second.
- **Zero is a bound too.** "0 swaps" means little without the exposure it was seen on. Zero events in an exposure of E bound the rate at 3.0 / E.

{{STATISTICS}}

## 5. Every test has its labels

{{TRACEABILITY}}

{{SETS}}

## 9. Quality control

{{QUALITY}}

## 10. Protocol and tools

{{PROTOCOL}}

## 11. Freeze and versions

{{FREEZE}}

## 12. Truth better than hand labels

{{TRUTH}}

## 13. Budget and shared passes

{{BUDGET}}

## 14. The cut list

{{CUTS}}

## 15. Evidence: the plan drawn on the real pool

{{EVIDENCE}}

## 16. Acceptance of this pack

{{ACCEPTANCE}}

## 17. Open questions for Aldemir

{{QUESTIONS}}

## 18. Follow-up edits outside this page

{{FOLLOW_UPS}}

## 19. Journal

{{JOURNAL}}
