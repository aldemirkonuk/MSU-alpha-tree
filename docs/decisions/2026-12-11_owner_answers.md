# Owner answers of 11 Dec 2026

Aldemir, 11 Dec 2026, in chat with the lead session.

## 1. "Yes, apply all": the 29 requirement edits of keeper batch 4

Asked: "Apply the 29 prepared requirement edits to the live requirements document?" Answer: "Yes, apply all".
Done the same day: changes CH-308 to CH-336, live main tab revision 902 to 924, 917 rows, 932 ids. The public copy
is `docs/requirements.md`. The acceptance paragraph no longer lets a target pass below itself.

## 2. "yes to all recommended, keep going until 100%"

This answered the list the lead had put to him. What it decides, item by item:

| Item | Recommended answer, now the decision | Where it is carried out |
|---|---|---|
| The two games recorded at 59.94 fps (labelling plan question OQ-GL-21) | One each: one becomes a held-out game, one a training game. The lead assigns them: Duke at Michigan State (720p) is held out, because it is a Michigan State game and the product is judged on those; Illinois vs Duke (1080p source) is a training game | Labelling plan 0.1.2 (game roles); until then nothing is tuned on the held-out one |
| Shot types, ST-Q1 | Add the codes turnaround and side-step; post-up becomes an attribute of a shot, not a type | Shot-type list 0.1.1; the schema column follows at the next schema version |
| Shot types, ST-Q2 | A shot is named by three labels: type, footwork, hand. Euro-step, hop and step-through are footwork | Shot-type list 0.1.1 |
| Shot types, ST-Q3 | Level 1 takes the play-by-play feed as the label of record; the classifier's agreement is reported beside the feed's measured error | Shot-type list 0.1.1 |
| Shot types, ST-Q4 | Finger roll, scoop and the releasing hand are labelled only on close-up or 1080p footage; elsewhere the shot stays a layup with hand unknown | Shot-type list 0.1.1 |
| NBA SportVU 2015-16 (checklist item FX-B-03) | Research-only source. Licence stays "unclear"; every threshold tuned on it carries the research-only tag; the large derived results file leaves the public repo and the repo keeps aggregates | `LICENSES.md`; the file moves with the identity pack 0.3.0 commit |

Found while carrying out the first row (labelling plan 0.1.2): the 59.94 fps recording of the Michigan State game
shows a game that was already a held-out gold game (code G05; the new recording is G37, the training recording is
G38). So "one each" was the only possible answer for it, and it adds a second, better recording of a held-out game,
not a new held-out game. A new held-out Michigan State game at 59.94 fps still needs one more recording of a game
that is in no set yet.

Not decided by this answer, because the list held no recommendation for them:

- His weekly labelling hours (checklist item FX-B-14). The labelling plan cannot be scheduled without the number.
- The Polymarket permission text, which only he can save into the private permissions folder.

Not covered, and still open with their recommended answers: the other owner questions of the labelling plan
(OQ-GL-20, 22, 23, 24, OQ-V7, OQ-V8), of the product build, of the reasoning engine and of the player profiles. They
were not on the list he answered, so they are not treated as decided.
