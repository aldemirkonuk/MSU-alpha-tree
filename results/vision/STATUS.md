# Vision stream: where it stands (2026-12-25)

Basis: two 120-second training clips (G30, G31); 13 short clips (G32, G35). Nothing feeds analytics.

## What works today

- **Court map from clicks.** A fixed-position camera model lands an unseen click 0.10 m away (median; 24 points, 4 stills). [1]
- **Camera from one still.** 15 of 15 stills matched a same-game still; 0 of 104 wrong-camera pairs did. [2]
- **Whole clips.** The new camera is accepted on 74% (G32) and 51% (G35) of frames and finds both ends. Error at one clicked frame per clip: 0.07-0.22 m. [19]
- **Short camera gaps** (5 frames) can be filled, always marked; hidden-gap test 0.064 m against a 0.10 m limit. Not yet wired in. [20]
- G30 and G31 still use the older line fit: 77% and 36% of frames. [4][7]
- **People are found.** About 10.5 per frame (G30), but 200 ids there, 277 on G31. [3]
- **Ankles are visible.** Both confident on 86.7% (G30) and 81.4% (G31) of player-frames with a court position. [4]

## Measured against truth, or only computed

Nothing below is validated.

- All 483 per-player parameters are "computable": defined, not checked. 199 have a simulated error. [5] Speeds beside camera gaps were wrong and are corrected (record 04).
- **New: parameters by possession and by player pair.** 76 defined (32 possession, 12 team, 12 offense-defense, 20 pair); none has an error figure. On 6 possessions of G30, 49% of possession time gets a value (pairs: 69%). Which colour group is which team is unconfirmed. The old court fit finds one end only on G30, so end-dependent values are unreliable. [15]
- **Court check.** Held-out clicks: 0.097 m median, 0.18 p90. Four stills are no result. The scorer's self-test fails: a 0.5 m shift raised the median by 0.44 and 0.42 m. [1]
- Standing-speed noise predicted from G30 matches G31: ratio 1.00 (0.88-1.12), 5 segments. [13]
- **Closeout table, description only.** 53 AI suggestions on G30, none confirmed by the owner: not labels. Of 120 shots: suggested closeout 14 of 46 made (30%; interval 19-45%), contest 27 of 63 (43%; 31-55%), uncontested 8 of 9. 42 of the 46 closeout shots are threes, so the rows cannot be compared. It says nothing about defense. [16]

## What did not work

- **Fitting all clicked stills together.** The deciding test was void; the current method stays. [21]
- **Jersey numbers.** First run: no number accepted (0 of 200 tracklets on G30, 0 of 277 on G31). Number-band crops are built, not yet run on real footage. [14][18]
- **Team colours.** No variant works on both clips: 6 of 48 pass on G30, 0 on G31 (over 5 confident players of one team on 50% of frames; 9% on G30). Team rules stay off on clips like G31. [12][17]
- **Unchanged negatives.** Line refinement (10 px off the clicks against 1 px by hand). [6] Offline linking (204 against 200 ids on G30). [7] Runtime score for court fits (rank correlation -0.20, n = 10). [9] Joint angles as fingerprints (screen position explains 52% of left-knee angle). [8] Tracking-only closeout detector (131 fires against 2 marked). [9] Agent clicks as truth (4.0 px median; the bar is 3). [10] Stops and cuts (no smoother passed in simulation). [11]

## Needed from the owner, in order of value

1. **Court truth clicks** at `/truth/index.html` (private address). Unlocks the first real court error.
2. **Closeout answers** at `/screens/closeouts_review.html`: 53 suggestions, about one hour (assumed). Unlocks a real closeout table and fitting the closeout rule. [16]
3. **Labels on training games (G30-G36, G38).** Every screen tag so far is on a gold game; none may train. Identity labels, about one hour (assumed), unlock tracking and identity scores.

## What runs where

- **Mac (CPU only):** code, tests, analysis. **Free Colab (T4):** detection, tracking, poses, jersey reading. [3]
- **Running on Colab:** the last clicked clips; players, poses and parameters on the new camera.
- **Prepared, not run:** jersey bands on the 720p clips, then a 1080p test on 60 seconds of training game G38. The recording may be enlarged 720p. [18]

## Sources (under `results/vision/`)

1 `validation.json`; 2 `ptz_from_clicks_g32_g35.json`; 3 `colab_run1.json`; 4 `ground_point_G30.json`, `ground_point_G31.json`; 5 `params_catalogue_G30.json`; 6 `anchor_fit_g32_g35_v0.json`; 7 `id_baseline_G31.json`; 8 `pose_profile_position_confound_G30.json`; 9 `decisions/`, board rows of 2026-12-25/26; 10 `blind_click_test.json`; 11 `kinematics_sim.json`; 12 `team_assign_G31.json`; 13 `params_catalogue_G31.json`; 14 `jersey_run1.json`; 15 `params_context_G30.json`; 16 `closeout_suggestions_G30.json`; 17 `team_assign_study.json`; 18 code, no results file: `src/msu_alpha/vision/jersey.py`, `track.py`, `tests/vision/test_track_fps.py`, `tools/vision/colab/vision_resolution_colab.ipynb`; 19 `ptz_clips_g32_g35.json`; 20 `camera_track_g32_g35.json`; 21 `ptz_joint_g32_g35.json`.
