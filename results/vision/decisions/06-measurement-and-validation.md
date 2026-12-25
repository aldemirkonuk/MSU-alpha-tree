# Decision: Measurement, validation and the claim of state of the art

Status: decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision

Every vision number carries one of five tiers, enforced in code: **computable**, **checked** (truth-free tests), **measured-dev** (error against human-confirmed truth on training games G30-G36, G38), **validated** (pass mark met on one logged holdout read, G25-G29), **gold-confirmed**. Only the last two feed analytics. "State of the art" is a separate claim, per layer only: a public test split, the official evaluator, a score above the best published one. It is never made for parameters. SportVU noise injection gives a *simulated* error; that is an estimate, not a tier.

## Why

- Measured here: line refinement is 10.2 px off the clicks against 1.3 px for the hand fit, which is in-sample. The gate passed a fit 125 px off. Standing players read up to 1.0 m/s. About 200 ids per 2 minutes for 13 people. A naive closeout rule fired 131 times against 2 labels. No parameter is checked against truth.
- Checked by the chair: only 4 of the 12 clicked frames have 6 points. Leave-one-out on 5 points is an exact 4-point fit. G25 and G26 have been read twice.
- Published elsewhere: SportsMOT is CC BY-NC 4.0, its test split scored on a CodaLab server; Deep-EIoU reports HOTA 77.2 (arXiv 2306.13074; github.com/MCG-NJU/SportsMOT). DeepSportradar has court calibration and ball 3D from arena cameras (arXiv 2208.08190).
- Assumed: DeepSportradar's licence allows private research.

## Rejected

- Builder's "validated on training games": tuning happens there, so the score is optimistic. Renamed measured-dev.
- Methods specialist's truth set on holdout stills: no daily signal, and it spends the holdout.
- Simulation as validation: standing-player noise understates motion, blur and occlusion.
- ICC and between-player variance marks now: they need verified identities, which do not exist.
- Public benchmarks only: not our footage. Truth-free proxies only: line cost does not track error.
- ARCHITECTURE.md bake-offs that choose on G25-G29: choosing moves to training games.

## Acceptance test

For the scorer, on training games only. Any failed line fails the test.

- An injected 0.5 m shift raises court median error by 0.5 ± 0.05 m.
- An injected identity swap lowers AssA.
- The G32/G35 check reproduces 1.3 and 10.2 px and reports metres.
- All 639 parameters carry a tier; none is above computable.
- The scorer refuses G25-G29 without a logged flag, and always refuses gold.

Layer pass marks, judged at the holdout read: court median ≤ 0.30 m, p90 ≤ 0.60 m, no accepted frame over 1 m in 150; detection recall ≥ 0.99, precision ≥ 0.98; HOTA ≥ 0.70, no two-person tracklet; identity 0 wrong in 300 locks; team ≥ 0.95; pose ≤ 4 % of box height after label noise; standing speed p95 ≤ 0.3 m/s; events precision ≥ 0.80, recall ≥ 0.70.

## First step

One day, Mac, CPU only, no video. Add `tier` to `src/msu_alpha/vision/params.py`. Write `src/msu_alpha/vision/score.py` and `tools/vision/score_run.py`: court error in metres from the existing private clicks (leave-one-out only with 6 or more points), game guard, read log. Add `tests/vision/test_score.py`. Output: aggregate `results/vision/validation.json`.

## Labels and data needed

All on training games; Claude pre-labels, the owner confirms.

- 100 court frames, 6 or more named points, wide and tight: about 1 hour.
- Six 30 s clips with corrected ids and team: time not established.
- 200 pose crops, 50 clicked twice blind: about 3 hours.
- The 53 closeout suggestions confirmed, with negatives.
- Holdout truth for the single read: sized later.

## Risks and open points

- Owner time limits every tier above checked.
- G25 and G26 are spent. Three unread holdout games give wide intervals.
- With four 6-point frames, the first court number is a harness test, not a result.
- Team, motion and event marks are panel proposals, not project requirements.
- Every report line prints value, unit, tier, interval, n, games, view class, coverage and read count.
