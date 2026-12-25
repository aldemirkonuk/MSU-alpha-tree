# Vision stream: where it stands (2026-12-25)

Basis: two 120-second training clips (G30, G31), 16 clicked stills (G32, G35). Nothing feeds analytics yet.

## What works today

- **Court map from clicks.** A fixed-position camera model lands an unseen click 0.10 m away (median). All points lie inside the key, on tight views; that is about click noise. [1][2]
- **Camera from one still.** 15 of 15 stills matched another still of their game (0.12 m median); 0 of 104 wrong-camera pairs did (easy ones). [2]
- **Not joined up.** Clip positions still use the older line-based fit: 77% of G30 and 36% of G31 frames get one. [4][7]
- **People are found.** About 10.5 per frame (G30), but 200 ids there, 277 on G31: one player holds many. [3]
- **Ankles are visible.** Both ankles confident on 86.7% (G30) and 81.4% (G31) of player-frames with a court position. [4]

## Measured against truth, or only computed

Tiers: computable, checked, measured-dev, validated, gold-confirmed. Only the last two feed analytics.

- All 483 parameters per tracked person are "computable"; 0 are higher. 199 have a simulated error; 0 resolved. Identity and team have no labels; no speed is checked against truth. [1][5][7][12]
- **Court check.** `validation.json` marks the held-out clicks "measured-dev": 0.097 m median, 0.18 p90, 0.205 worst (24 points, 4 stills; old method 0.20 and 0.61 m). In-sample lines stay "computable" (0.069 m, 73 points, 15 stills). Its own note: with 4 stills this tests the scorer and is not a result. Measured-dev at best. [1]
- The scorer's self-test fails on real clicks: a 0.5 m shift raised the median 0.44 m in-sample, 0.42 m held-out (asked: 0.5 ± 0.05). [1]
- No holdout read; nothing validated.

Files that disagree:
- Shift test: record 06 still says 0.459 (met) and 0.338 m.
- `validation.json` calls the held-out stills "wide"; record 02 says all are tight.
- G30 standing-speed ratio: record 04 says 0.92, `param_error_G30.json` 1.38.
- Record 06 cites a gate-passing fit 125 px off; [6] withdraws it.

## What did not work

- **Line refinement.** About 10 px off the clicks against 1 px for the hand fit (12 frames). Three had mis-named points; without them 5.7 against 1.0 px (reviewer's recount, 9 frames). [6]
- **Offline linking.** No clear gain: 204 against 200 ids (G30), 254 against 277 (G31). Cut test: 4.2% and 4.8% wrong relinks; the 3% limit lies inside both intervals (1.6-9.8%, 2.0-10.3%). [7]
- **Single-view joint angles as fingerprints.** Screen position and box size explain 52% of left-knee and 65% of left-hip angle (elbows 0-13%; 28 tracks). No signature shown. [8]
- **Tracking-only closeout detector.** 131 fires against 2 marked closeouts, none owner-confirmed; record text only. [9]
- **Agent clicks as truth.** 4.0 px median, 11.1 px p90 from the owner's clicks (73 points); the bar is 3 and 8. Only free-throw line ends pass (2.8/6.1 px). [10]
- **Stops and cuts.** In simulation no smoother met the line (1.31 to 3.15; 1.0 passes). [11]
- **Team colours on G31.** Over 5 confident players of one team on 50% of frames (9% on G30). [12]

## Needed from the owner, in order of value

1. **Court truth clicks** at `/truth/index.html` (private address). Records say 30-45 minutes (02) or 1 hour (06), assuming he only confirms agent clicks; that failed, so time is unmeasured. Unlocks the first real court error, the base of every position and speed.
2. **Closeout answers** at `/screens/closeouts_review.html`: 53 suggestions, about one hour (assumed). Unlocks fitting the closeout rule; a score also needs G31 labels. [9]
3. **Labels on training games (G30-G36, G38).** Every screen tag so far is on a gold game and may train nothing. Identity labels, about one hour (assumed), unlock tracking and identity scores.
4. **A roster per game.** Time not established. Unlocks names from team plus jersey number.

## What runs where

- **Mac (CPU only):** code, tests, light analysis.
- **Free Colab GPU (T4):** detection, tracking, poses; 5-9 frames per second. [3]

## Sources (under `results/vision/`)

1. `validation.json`
2. `ptz_from_clicks_g32_g35.json`
3. `colab_run1.json`
4. `ground_point_G30.json`, `ground_point_G31.json`
5. `params_catalogue_G30.json`
6. `anchor_fit_g32_g35_v0.json`
7. `id_baseline_G31.json`
8. `pose_profile_position_confound_G30.json`
9. `decisions/` (records 02-06, README)
10. `blind_click_test.json`
11. `kinematics_sim.json`
12. `team_assign_G31.json`
