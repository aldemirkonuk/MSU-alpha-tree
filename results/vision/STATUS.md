# Vision stream: where it stands (2026-12-26)

Basis: two 120-second training clips (G30, G31), 16 clicked stills (G32, G35). Nothing feeds analytics.

## What works today

- **Court map from clicks.** A fixed-position camera model lands an unseen click 0.10 m away (median). All points lie inside the key; that is about click noise. [1][2]
- **Camera from one still.** 15 of 15 stills matched another still of their game (0.12 m median); 0 of 104 wrong-camera pairs did. [2]
- **Not joined up.** Clip positions still use the older line-based fit: 77% of G30 and 36% of G31 frames get one. [4][7]
- **People are found.** About 10.5 per frame (G30), but 200 ids there, 277 on G31. [3]
- **Ankles are visible.** Both ankles confident on 86.7% (G30) and 81.4% (G31) of player-frames with a court position. [4]

## Measured against truth, or only computed

Tiers: computable, checked, measured-dev, validated, gold-confirmed. Only the last two feed analytics.

- All 483 parameters per tracked person are "computable"; 0 are higher. 199 have a simulated error, 0 resolved. Identity and team have no labels; no speed is checked against truth. [1][5][7][12]
- **Court check.** `validation.json` marks the held-out clicks "measured-dev": 0.097 m median, 0.18 p90, 0.205 worst (24 points, 4 stills; old method 0.20 and 0.61 m). In-sample lines stay "computable" (0.069 m, 73 points, 15 stills). With 4 stills this tests the scorer; it is not a result. [1]
- The scorer's self-test fails on real clicks: a 0.5 m shift raised the median 0.44 m in-sample, 0.42 m held-out (asked: 0.5 ± 0.05). [1]
- Standing-speed noise predicted from G30 matches G31: ratio 1.00 (0.88-1.11), 5 segments. No truth involved. [13]
- No holdout read; nothing validated.

Settled: the held-out stills are "wide" by the scorer's rule (15.5-21.2 m of floor across the picture), so `validation.json` stands; [2] still says "all tight views". [9]

## What did not work

- **Jersey numbers.** First run: no number accepted on any tracklet (0 of 200 on G30, 0 of 277 on G31); torso crops are a median 34-35 px tall, a digit about 10 px. Naming by team plus number has no input at 720p wide views with this reader. [14]
- **Line refinement.** About 10 px off the clicks against 1 px for the hand fit (12 frames). Three had mis-named points; without them 5.7 against 1.0 px (9 frames). [6]
- **Offline linking.** No clear gain: 204 against 200 ids (G30), 254 against 277 (G31). Cut test: 4.2% and 4.8% wrong relinks; the 3% limit lies inside both intervals (1.6-9.8%, 2.0-10.3%). [7]
- **Runtime score for court fits.** Over all keyframe pairs no ranking of the error is shown on the stills: rank correlation -0.20 (n = 10; -0.89 to 0.66). [9]
- **Single-view joint angles as fingerprints.** Screen position and box size explain 52% of left-knee and 65% of left-hip angle (elbows 0-13%; 28 tracks). [8]
- **Tracking-only closeout detector.** 131 fires against 2 marked closeouts, none owner-confirmed; record text only. [9]
- **Agent clicks as truth.** 4.0 px median, 11.1 px p90 from the owner's clicks (73 points); the bar is 3 and 8. Only free-throw line ends pass (2.8/6.1 px). [10]
- **Stops and cuts.** In simulation no smoother met the line (1.31 to 3.15; 1.0 passes). On G30 the Kalman smoother failed 2 of 5 checks; the moving average stays. [11][13]
- **Team colours on G31.** Over 5 confident players of one team on 50% of frames (9% on G30). [12]

## Needed from the owner, in order of value

1. **Court truth clicks** at `/truth/index.html` (private address). He clicks himself; time unmeasured. Unlocks the first real court error.
2. **Closeout answers** at `/screens/closeouts_review.html`: 53 suggestions, about one hour (assumed). Unlocks fitting the closeout rule; a score also needs G31 labels. [9]
3. **Labels on training games (G30-G36, G38).** Every screen tag so far is on a gold game; none may train. Identity labels, about one hour (assumed), unlock tracking and identity scores.

Rosters for G30 and G31 exist (private); they name nobody until numbers are readable.

## What runs where

- **Mac (CPU only):** code, tests, analysis.
- **Free Colab GPU (T4):** detection, tracking, poses, jersey reading; tracking at 5-9 frames per second. [3]

## Sources (under `results/vision/`)

1. `validation.json`
2. `ptz_from_clicks_g32_g35.json`
3. `colab_run1.json`
4. `ground_point_G30.json`, `ground_point_G31.json`
5. `params_catalogue_G30.json`
6. `anchor_fit_g32_g35_v0.json`
7. `id_baseline_G31.json`
8. `pose_profile_position_confound_G30.json`
9. `decisions/` (records 01-06, README)
10. `blind_click_test.json`
11. `kinematics_sim.json`
12. `team_assign_G31.json`
13. `params_catalogue_G31.json`, `kinematics_in_params.json`
14. `jersey_run1.json`
