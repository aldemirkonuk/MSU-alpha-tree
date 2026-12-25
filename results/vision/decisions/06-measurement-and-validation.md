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

## Outcome of the first step (2026-12-25; numbers as `validation.json` stands after round two)

Built: `src/msu_alpha/vision/score.py`, `tools/vision/score_run.py`, `tests/vision/test_score.py`, tiers in `params.py`. Results: `results/vision/validation.json` (G32, G35; 16 clicked stills, 15 scored). Since round two the scorer makes every fit itself from the clicks, with the fixed-centre camera of record 02; it reads no saved fit.

Acceptance lines:
- 0.5 m shift (asked: a rise of 0.5 ± 0.05 m): the median rises 0.441 m in-sample (73 points, 15 stills) and 0.424 m on leave-one-out (24 points, 4 stills). Not met on either. The error before the shift is 0.069 and 0.097 m, and the line can only hold where that is under 0.025 m. It is exact on clean synthetic clicks (`tests/vision/test_score.py`). (First version, from saved fits: 0.459 and 0.338 m.)
- Identity swap lowers AssA: shown on synthetic tracks in `tests/vision/test_id_score.py`; not in `validation.json`.
- Old check (1.3 and 10.2 px): not run any more. Those were the clicks against the hand fits and line-refined fits saved before the naming fix, and the scorer no longer reads saved fits. The last run that did gave 1.31 and 10.29 px (earlier version of the file, in the git history). The line is neither met nor failed.
- Tiers: all 483 parameters are computable, none higher (met).
- Guard: holdout without a flag refused, gold always refused (met).
- Added self-check: the scorer's leave-one-out equals the reviewed `ptz_from_clicks_g32_g35.json` (n = 24, every figure within 0.0015 m): passed.

Leave-one-out court error (24 points, 4 stills): fixed-centre camera 0.097 m median, 0.18 m p90, 0.205 m worst; free homography 0.204, 0.609 and 1.287 m. The file tags these lines "measured-dev" and "wide"; the view class is right by the scorer's rule (record 02, later outcomes). With 4 stills this tests the harness; it is not a result. Layer pass marks: not yet run; no holdout read was made.

Amended: read "all 639 parameters" as "all 483". The shift line holds on clean synthetic clicks only; the owner decides where it applies. The third acceptance line cannot be run as written; the owner decides whether to drop or replace it. Under "Why", "The gate passed a fit 125 px off" is withdrawn by `results/vision/anchor_fit_g32_g35_v0.json` (correction of 2026-12-25): the gate was shown a fit made from mis-named points, and with the names fixed that still's fit is 1.6 px off its clicks. Not withdrawn: line refinement moves fits off the clicks (about 10 px against 1), though the exact 10.2 and 1.3 px are stale, since the refined fits started from the old hand fits.
