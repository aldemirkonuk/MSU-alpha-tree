# Gold-v1 label sets: the full records

Date: {{DATE}}. Version {{VERSION}}. Status: {{STATUS}}

This page is generated from `config/gold_v1/sets_*.yaml`, `config/gold_v1/core.yaml` and `results/gold_test/sampler.json` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/sets_template.md`). Do not edit it by hand.

It is the reference behind `docs/data/gold_v1_plan.md`: for each of the {{N_SETS}} label sets the whole record. What one label is, every part of its n with the `power.py` call that gives it, the tests that read it and what each computes, the numbers the requirements name and what those numbers can show, the strata and the sampling rule, what is left out, the pre-label rule, the time per work item with its evidence, the agreement rule, what exists already, how the draw came out on the real pool, and the notes of the record. How to label is in `docs/data/gold_v1_guide.md`.

Games appear by code only. Units are seconds, metres, frames and hours of Aldemir's active time.

{{SETS}}
