# Decision: Tracking and identity

Decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision

Track in two passes on a saved detection set. Pass 1 makes short, pure tracklets: the existing tracker with online revival switched off, cutting where boxes overlap. Pass 2 links tracklets offline inside each shot under hard rules: no time overlap, same team, at most 10 m/s in court metres where both ends are registered, at most 5 players per team at once. Across shots only team plus jersey number, read twice, names a player; everything else stays an anonymous chain or "unknown".

## Why

Measured here (training G30, 120 s, tracker v2; chair's recount):
- 202 ids for about 13 people in 2 shots. 47 ids under 1 s hold 1% of boxes; 91 ids of 5 s or more hold 85%.
- 136 tracks end mid-picture; 68 of them end overlapped; only 52 have a new id close by within 1 s. Short-gap linking alone removes under half the surplus.
- 12% of online revival joins imply over 8 m/s.
- The revival feature drops lightness, so white kit and referees look alike (code).
- The existing linker (2 s gap, one successor, no court or team) took 267 ids to 241.

Published elsewhere (as recorded in ARCHITECTURE.md, not re-checked): GTA-style split-and-link lifts SportsMOT HOTA 77.2 to 81.0 and AssA 67.6 to 74.5, on clips without cuts.

Assumed: kit colour separates teams, not teammates; digits of about 10 px will name few boxes.

## Rejected

- Keep online revival and link on top (builder): kit colour cannot split a wrong same-team join.
- Learned appearance embedding now (methods): needs pose polygons and training; teammates share kit.
- More online tuning or a bigger detector: measured gains of 8 to 10 ids.
- Mask tracking everywhere: too slow for a free T4.
- Learned association: no identity-labelled training clips.
- Jersey numbers first: reads need pure tracklets.
- Paired bootstrap over four clips: too few units.

## Acceptance test

Eight 60 s clips from four development games: G30 and G31 for fitting, two untouched games from G32 to G36 or G38 for judging; one wide and one tight or contact clip each. No holdout or gold reads.

Scored on the saved detections: ids per player per shot, IDF1, AssA, purity (share of a chain's boxes on its main person), wrong-link share.

Pass, on every judging clip against tracker v2: ids per player per shot at least halved; IDF1 up at least 10 points; purity at least 0.97; wrong links at most 3%. Naming: zero wrong among locked labels, coverage reported. Any clip missing any bar is a fail.

## First step

One working day.
- Colab T4: `tools/vision/m0_track.py` saves raw detections with index, score, floor-filter flag and torso Lab colour including lightness, for G30 and G31, and writes private crop sheets with head rows cut off.
- Mac, no video: new `tools/vision/id_score.py` with synthetic tests; `link_tracklets.py` reads the cache.
- Score tracker v2, pass 1 alone, and perfect linking of pass 1 as the ceiling.

## Labels and data needed

Eight minutes, about 100 player-minutes. Per tracklet of 1 s or more: team and number, team and "unknown", referee or other, plus swap frames. Claude drafts from baseline tracklets, blind to the linker; the owner confirms, about one hour (assumed). Unconfirmed scores are marked as such. It also counts tracklets with a readable number. Rosters per game are needed.

## Risks and open points

- Team assignment is unvalidated: 22% of full frames show 6 or more in one team. Veto only when confident.
- Tight views lose registration, so the speed rule is absent there.
- Long absences rejoin only by number or the 5-per-team rule.
- The floor filter may cause flicker; ablate it on the cache.

## Outcome of the first step (2026-12-25)

Built (Mac part): `tools/vision/id_score.py`, the pass-2 linker `tools/vision/link_tracklets.py`, detection-saving flags in `m0_track.py`. Measured on the older Mac tracks, without truth. `results/vision/id_baseline_G30.json` has since been rewritten by the second step and no longer holds these numbers; the headline (202 ids to 170) is on the board row of 2026-12-25T15:00Z.

- G30, 120 s, 37,987 boxes, tracker v2: 202 ids.
- Pass 2 on those tracks, 15-frame gap limit: 32 links, 170 chains. Not halved.
- About half (104 chains) needs a 60-frame gap. There the cut test joins 23% of cuts to the wrong track (n = 26). At 15 frames: 1.5% (n = 67).
- Stand-in for pass 1 (tracks cut at overlaps): 1,982 tracklets, 256 chains after pass 2.
- Joins inside tracker v2 ids: 10.2% imply over 10 m/s (n = 1,025).
- Acceptance test: not yet run. No identity labels exist, so IDF1, AssA, purity and wrong links are not reportable.

No text of the record is contradicted. Open: hard rules alone do not halve ids at a safe gap. The 15-frame gap, 1.0 m speed slack and reach rule are builder additions.

## Outcome of the second step and the first jersey run (2026-12-25 and 2026-12-26)

Results: `results/vision/id_baseline_G30.json`, `id_baseline_G31.json`, `team_assign_G30.json`, `team_assign_G31.json`, `jersey_run1.json`. Saved detections and pass-1 tracklets now exist (Colab cache); no results file shows the first step's crop sheets made. No identity labels: nothing here is scored against truth.

- Ids per 120 s clip: tracker v2 with revival 200 (G30) and 277 (G31); pass 1 alone 268 and 354; pass 1 plus offline linking at the 15-frame gap 204 and 254.
- Offline linking does not clearly beat online revival on G30; G31 confirms that reading.
- Cut test at the 15-frame gap, 40 draws: 4.2% wrong relinks on G30 (41 of 981), 4.8% on G31 (51 of 1,073). With every long tracklet counted once the intervals are 1.6 to 9.8% and 2.0 to 10.3%, so the record's 3% lies inside both: above the limit as a tendency, not a finding.
- Team groups on G31 are not two teams of five: more than 5 confident players of one team on 50% of frames (9% on G30). The same-team and 5-per-team rules must not be trusted on G31.
- Jersey numbers, first run (Colab T4, commit c1cbffd; PARSeq, a general scene-text recogniser, on torso crops of every third frame, voted per tracklet, checked against a private roster): NEGATIVE. No number accepted on any tracklet: 0 of 268 (pass 1) and 0 of 200 (tracker v2) on G30, 0 of 354 and 0 of 277 on G31; one confident read in total. Torso crops are a median 34 to 35 px tall (p10 27, p90 43 to 46), so a digit is about 10 px; median read confidence 0.35 to 0.36.
- What that changes: the naming rule (team plus jersey number, read twice) has no input yet. At 720p in wide views with this reader no player can be named, across shots or within one; every chain stays anonymous or "unknown", and identity rests on tracking alone, about 200 ids per 2 minutes. The naming line of the acceptance test (zero wrong among locked labels) cannot be run: there are no locks.
- Untested levers, none assumed to work: the 1080p training recording, moments with larger players (free throws, close-ups), super-resolution before reading, a recogniser trained on jersey crops.
- Acceptance test: not run.

Amended: the assumption "digits of about 10 px will name few boxes" is measured: they name none with this reader. Pure pass-1 tracklets did not make numbers readable (0 of 268 and 0 of 354). The team veto holds only where the colour groups look like two teams of five, which G31's do not.

## Amendment: a jersey reader trained on drawn numbers (2026-12-26)

**Decision (provisional, untrained).** A small classifier (readable or not, tens, units), trained on drawn numbers 0, 00 and 1-99, reads the torso crop. Looks at least 10 frames apart are combined by log-likelihood. "No number" is learned from drawn blanks, half-hidden numbers and, down-weighted, G32 shorts patches.

**Why.** Run 2 on G30: 114 of 115 confident looks are on either roster (uniform guessing: 24%), so wrong-team reads may be kit-group errors. Most checks therefore ignore kit groups.

**Rejected for now.** Fine-tuning PARSeq, self-training (locks in misreads), frame averaging, outside jersey data (licence unread).

**Roster.** Only a check, never an input, tie-break or veto.

**Acceptance, fixed now.** Threshold chosen on G30, then G31 once:
1. At least 30 tracklets named, 6 numbers, none over 25% of names.
2. Off both rosters, corrected for lucky hits: 95% upper bound at most 20%.
3. No number in two places at once, unless both teams wear it.
4. Kit matches roster side: at least 75% of 12 or more, lower bound above 50%.
5. Shorts control: names on at most 1% of tracklets.
6. Tracklet halves disagree at most 5%.
7. At least 15% of tracked frames named.

Missing only 7: clean, not useful. A pass is "computable", never a lock.

### Settled before the run (2026-12-25, stream owner)

Gate D keeps motion blur up to 5 px and contrast down to 15; the milder readings are shown beside it and do not count. The drawn crop shapes and the weight of real cloth stay as built. A change needs a new amendment before any result is read.

## Why tracks break (2026-12-25)

`results/vision/track_breaks_g32_g35.json`; first 13 clips, 1,028 ids.

- 590 ids are on the floor (referees included), 324 are in shots without a camera position, 62 never get a position and 52 are outside the lines. Some of the 324 may be main views the camera missed.
- A perfect linker would still need about 239 ids for the 590, if every id is one person throughout.
- On G32, tracks ending inside the picture: 35% merge with or pass behind another person, 30% lose the floor flag, 24% have no detection, 8% are there but not matched, 3% are thrown away with the camera motion. The order depends on looking 5 frames ahead; at 20 frames, missing detections lead.
- **No repair adopted.** 26 settings were tried on G32 and 10 met the rule written beforehand. The one with the fewest ids (470 to 310 on G32, 227 to 184 on G35) failed its single confirmation on G35: more shirt-colour changes inside a track and slightly more swaps behind another person. The misses are small and rest on 11 ids.
- G35 is used up for this family. The next attempt needs another training game with clicked keyframes (G33, G34, G36 or G38), and should test replacing the colour-based floor flag by the court camera.

### Note on one font (2026-12-26, before any training)

Graduate draws its zero with a dot inside, which no jersey has. The dot is removed; the shape check is unchanged and every other digit of all nine font sets passes it. Two earlier starts of the notebook ended at the font step (a busy font server, then this dot); nothing had been trained or read.

### Outcome of the drawn-number reader (2026-12-26)

**Gate D failed; no real crop was read.** `results/vision/jersey_run3_gate.json`: 3 million drawn samples, 49 minutes.

- Exact numbers in two unseen fonts: 68.7% (interval 68.0 to 69.3), 80% needed. False reads on blanks: 0 of 20,000.
- The milder readings miss as well: 76.6% with little motion blur, 75.6% with fair contrast. No reading of the gate would have passed it.
- G30 and G31 stay unread by this reader. The weights are kept privately and are not used.
- A second attempt needs a new amendment that says what changes and why. This gate has now been seen once, so it should be judged on other unseen fonts.

## Amendment: second attempt at the drawn-number reader (2026-12-26)

**Attempt 1 failed gate D: 68.7%, 80% needed.** That verdict stands; its weights stay barred from real crops.

**Pilot first** (one session; bars in points):
- Attempt 1 scored on training fonts, Quantico and Teko, then with blur, contrast and noise made mild.
- Four short training arms. Causes shown: *length*, old net trained on, +3; *net*, larger net with a finer map against the old one, both from scratch, +3; *fonts*, Quantico and Teko added to training, +5 on them.
- No bar met: the line stops at 720p. Otherwise one resumable full run changes only what was shown. A second failure ends the line.

**Gate E, drawn track pieces**, because names come from many looks. Number, font, kit and contrast stay fixed; no look has milder ranges than gate D. Frozen fusion, three unseen font families, scored once:
1. Pieces with 3 or more readable looks: at least 80% named correctly (margin 5), each family at least 70%.
2. Wrong among names: 95% upper bound at most 1% (margin 3).
3. Blank pieces named, half-hidden pieces named wrongly: the same bound each.
4. One look, gate D's ranges, new fonts: at least 5 points above attempt 1.

**Not an easier gate.** Gate D is printed first. Attempt 1 takes gate E before the full run; if it meets 1 to 3, gate E proves nothing and gate D's 80% is required too.

G30 and G31 conditions are unchanged.

### Settled before the pilot (2026-12-26, stream owner)

- Stop the line if attempt 1's weights meet conditions 1 to 3 of gate E and the best pilot arm stays under 75% in the training fonts.
- Condition 2 of gate E covers named pieces with at least 3 readable looks, as built. Wrong names on the other pieces are reported beside it.
- State: the pilot is built (`tools/vision/colab/vision_jersey_train_colab.ipynb`, commit placeholder not set) and has **not** been run. Work paused by the owner.

## Who is on the floor: court camera against colour (2026-12-26)

`results/vision/floor_test_g32.json`, G32 only. **Nothing is adopted or confirmed.**

- The colour flag is false for 81% of confident boxes in the painted lane. With a 1.0 m margin the camera flag accepts 11,658 boxes that colour refuses, 9,408 of them inside the lines, and refuses 43 that colour accepts.
- As a tracker input it does not help by itself: 479 ids against 470 today, because the tracks then end behind other people instead.
- Together with three tracker settings that already failed on G35 (there with one more), it passes the written rule on G32 with 363 ids. The pass is weak: it holds in 5 of 11 random draws of the crossing scenes, the colour flag with the same settings gives fewer ids (344) and passes 7 of 11, and frames with more than 13 people rise from 0.1% to 15%.
- One setting is frozen by hash for a single reading on G34, which needs clicked keyframes: 12 main-camera stills with at least 6 points each, and 8 clips. Open first: whether 12 of the 24 G34 truth stills may be used for fitting. Any edit to the hashed tracker files blocks the confirmation.
- Hidden feet push the floor point away from the camera: 0.6 m with a tenth of the box hidden, 1.2 m with a fifth.
