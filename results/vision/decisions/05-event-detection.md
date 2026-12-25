# Decision: Event detection from tracks and labels

Decided 2026-12-25 by a three-agent panel for the vision stream; provisional until the acceptance test is met.

## Decision

Events are detected at play-by-play anchors, not by scanning all play. Closeouts at field-goal attempts come first: a three-way call (closeout, defender already there, open) from a displacement rule with two fitted numbers, abstaining when tracks or registration break. Learned models wait for confirmed labels; screens, coverages, cuts and hustle actions stay human counts until ball position and stable identity exist.

## Why

Measured here:
- The frame-wide closing-speed rule fired 131 times against 2 labelled closeouts.
- A standing player reads up to 1.0 m/s; position scatter is 6 cm median. A gap change of metres clears this noise; speed does not.
- The G30 suggestion file holds 120 attempts with clip time, clock and shooter name, but no shot location. Alignment is high on 126 of 137 possessions.
- Team assignment is unvalidated: only 41% of well-tracked frames show four or five players in both teams.
- All 50 owner screen tags are on G05, a held-out game (config/gold_v1/core.yaml). None may train or tune anything.

Published elsewhere:
- McQueen, Wiens and Guttag (Sloan 2014): rules plus a classifier on NBA tracking with the ball; 82% sensitivity, 80% positive predictive value for on-ball screens.
- The 69% coverage accuracy quoted from McIntyre et al. (Sloan 2016) could not be confirmed.

Assumed:
- Clip times come from stills at 1.5 fps, so anchors may be 0.5 s off. Features use the minimum gap in a window, not a release frame.

## Rejected

- Frame-wide speed detector: failed as measured.
- Shooter from play-by-play shot location: the file has no locations.
- Regression or boosted trees now: no confirmed positives. Revisit at 150.
- Temporal or video spotting networks: thousands of labels per class (assumed).
- Vision-language model as detector: suggestions only.
- Movement-grammar closeout rule as is: pass-triggered, needs the ball.
- Screen and coverage detection now: no ball, no usable labels.

## Acceptance test

Fit the two numbers (gap closed, window length) on G30 only. Freeze. Score once on G31 against owner-confirmed labels for every attempt. All must hold:
- At least 60% of attempts evaluable (both players tracked and registered through the window).
- On evaluable attempts: closeout precision at least 0.75, recall at least 0.70.
- F1 at least 0.10 above "always closeout" (0.55 at a 38% rate).
- Closeout rate among abstained attempts, by owner label, within 15 points of the evaluable ones.

Any miss is a fail. Report intervals (about 45 positives). A tight-view game (G32 or G35) is reported separately. G25-G29 are not read.

## First step

One working day, G30 only.
- Add `src/msu_alpha/vision/events.py` and `tools/vision/closeout_eval.py` with a synthetic test. The label loader refuses any game outside the training list.
- Cut 4 s windows around the 120 anchors (about 14,400 frames), copying clips read-only.
- Colab T4: detect, track, register, assign teams (existing notebook). Mac: code and tests only.
- Shooter by one click per window.
- Report the evaluable share before fitting. Below 50%: two clicks (shooter and defender) and fix team assignment first.

## Labels and data needed

- Owner labels 30 G30 attempts blind first, to measure suggestion bias.
- Owner then confirms the 120 G30 attempts and labels G31: about one hour each (assumed).
- AI suggestions pre-fill review on training games only and never score anything.
- New screen and hustle tags go on training games (G30-G36, G38). Every label file passes the leak check.

## Risks and open points

- The shooter click is an oracle input; unattended performance will be lower.
- A wrong team call picks a teammate as defender.
- Registration can pass its gate while badly wrong on tight views.
- Closeouts without a shot (7 of 53 suggested) are out of scope.
- T4 speed is unmeasured; one scoring game is a development check only.

## Outcome of the first step (2026-12-25)

Built: `src/msu_alpha/vision/events.py` (three-way call or abstention with a reason; the label loader refuses non-training games and unconfirmed files), `tools/vision/closeout_eval.py`, `tests/vision/test_events.py`. Review fixed one bug: a short hole in the defender's track read as a closed gap.

Dry run on the tracked G30 clip (120 s). The aggregate is private; no results file yet.
- 7 shot anchors from 6 possessions fall inside the clip. 77% of its frames are registered.
- 4 of 7 windows are registered throughout.
- No shooter click exists. So the evaluable share is at most 4 of 7 (0.57; 95% interval 0.25 to 0.84).
- Averaged over candidate shooters it is 0.25 at a 2 s window.
- Fixed constants the record does not name: 2.0 m contest distance; "tracked" means 80% of frames, no hole over 0.5 s.

Acceptance test: not yet run. Nothing is fitted or scored: no owner-confirmed labels, the 120 windows are not cut.

No text of the record is contradicted. Open: with n = 7 the first step's 50% rule is undecided.

## Later note (2026-12-25)

Nothing in this record's outcome changed; no results file exists for it yet. One result elsewhere bears on its acceptance test: the colour groups on G31, the scoring clip, are not two teams of five (more than 5 confident players of one team on 50% of frames, 9% on G30; `results/vision/team_assign_G31.json`). The risk "a wrong team call picks a teammate as defender" is therefore live on G31: team assignment has to be fixed or clicked there before the rule is scored.
