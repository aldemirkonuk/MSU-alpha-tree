# Freeze-exit checklist

Date: {{DATE}}. Version {{VERSION}}. Status: {{STATUS}} (baseline {{BASELINE}}).
Last run of the checker: {{RUN}}, at commit {{HEAD}}, private store {{PRIVATE}}.

This page is generated from `config/freeze_exit.yaml` and `results/freeze_exit/status.json` by `tools/specgen/freeze_exit/gen_doc.py` (prose from `tools/specgen/freeze_exit/doc_template.md`). Do not edit it by hand. Sections 1 and 2 are for Aldemir and take about ten minutes to read. The rest is the record.

## The verdict

{{VERDICT}}

{{STATE}}

## 1. Aldemir's list: what blocks on you

Each line is a question with the recommended answer. "Yes to recommended" is a full answer. Say it in chat; the lead session writes it down where the check looks.

{{HIS_LIST}}

## 2. Also yours: does not block

Nothing here holds up a build step. The rows are in the order of the first-week plan. "Yes to all recommended" answers every row that has a recommended answer; the rows without one need a fact or an action from you.

{{HIS_OTHER}}

## 3. What the sessions do

### 3.1 On your answers

{{ON_YOUR_ANSWER}}

### 3.2 Without waiting for you

Every blocking item of a session that is open, in the order of the exit sequence (section 8). The last column is what the checker found on its last run.

{{WITHOUT_YOU}}

## 4. What waits for film or for MSU staff

None of these blocks a step of P0. Each has a place where it will be settled.

{{WAITS}}

## 5. How to read the rest

{{SCOPE}}

{{COUNTS}}

{{HOW_TO_READ}}

The principles of the exit:

{{PRINCIPLES}}

## 6. The seven other packs on the last run

Read from each pack by the checker when it ran. Nothing in this table is typed in.

{{PACKS}}

## 7. The items, section by section

{{SECTIONS}}

## 8. The exit sequence

{{EXIT_SEQUENCE}}

## 9. The first week

{{FIRST_WEEK}}

## 10. Risks accepted at exit

{{RISKS}}

## 11. What this list leaves out

{{CUT}}

## 12. Journal

{{JOURNAL}}

## Commands

{{COMMANDS}}
