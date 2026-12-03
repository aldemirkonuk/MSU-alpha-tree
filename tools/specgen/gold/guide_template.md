# Gold-v1 labelling guide (draft)

Date: {{DATE}}. Pack version {{VERSION}}, guide version {{GUIDE_VERSION}}. Status: {{STATUS}}

This page is generated from `config/gold_v1/guide.yaml` and the set records `config/gold_v1/sets_*.yaml` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/guide_template.md`). Do not edit it by hand: correct the YAML and run the script. The plan behind it (how many labels, why, in which order) is `docs/data/gold_v1_plan.md`.

## 0. What this page is

{{SCOPE}}

{{SOURCE_NOTES}}

How to review it. Read sections 1 to 4 once. Then read a chapter when its set is about to open; the chapters stand in the order of labelling. There are {{N_CHAPTERS}} chapters and {{N_CONFIRM}} points marked "for you to confirm". A chapter counts from the moment you have confirmed or corrected its points; from then on every label row cites the guide version. When a case comes up that no rule decides, mark the item unsure, and the case becomes an edge case of the next guide version.

Texts taken from the set records say "he" and "the owner"; they mean you, the labeller. Units are seconds, metres and frames. Games appear by code only.

## 1. General rules

These are your own rules from the turnover review, made general. Each chapter cites them by id.

{{GENERAL_RULES}}

## 2. How to mark

{{PROCEDURES}}

**Clip windows.**

{{WINDOWS}}

## 3. The frame that stands for an event

Every time label is one of these frames. Mark this frame, not the one on which the event looks clearest.

{{ANCHORS}}

## 4. What is stored with a label, and what happens to it

Stored with every label: {{LABEL_ROW}}.

A label has a source ({{LABEL_SOURCE}}) and a status ({{LABEL_STATUS}}). Only a label you made or confirmed is gold.

**When a label fails a check.**

{{FAILED}}

**When two labels of one item disagree.**

{{ADJUDICATION}}

**The checks the session runs on every batch.** An item that fails one comes back to the head of your queue with the check named.

{{CHECKS}}

## 5. The chapters

{{CONTENTS}}

{{CHAPTERS}}
