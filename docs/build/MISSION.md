# Build mission (from 3 Dec 2026)

The build freeze was lifted by Aldemir on 3 Dec 2026. His words: "create a SOTA harness and structure to tackle this
mission and keep working until achieving goal ... SOTA level tracking architecture that we can even dissect even if
shoe size matters or not, or other hyper far-fetched parameters that once thought impossible to measure."

## The goal in one line

From one broadcast feed of a college basketball game: where all ten players and the ball are, who each one is, what
their bodies are doing, and what happens, with a stated error on every number, good enough to test any hypothesis
about what wins games, down to physical details nobody measures today.

## The owner's finish line (4 Dec 2026)

"Have a full end product with every parameter working 95% conf without overfitting."

Made testable, that means:

- **Full end product:** a game goes in (video, play-by-play, market prices) and the product pages come out (live
  panel, post-game report, player card, movement fingerprint, market comparison), with run records, no manual step.
- **Every parameter:** each number the product shows is in the metric registry or a pack, with its definition.
- **Working at 95 % confidence:** each parameter has a target and is accepted only when the lower end of its 95 %
  interval meets the target (for a "never wrong" parameter: the upper end of the 95 % bound on the error rate is under
  the limit). The interval is computed with games as the sampling unit, not frames.
- **Without overfitting:** the interval is measured on games that were never used to choose a model, a threshold or a
  feature. Games are split once, by game, into development and held-out sets; the held-out list is frozen and private;
  a parameter tuned after looking at held-out games loses its acceptance. Tests of whether something matters are
  written down before the data is looked at.
- **Honest remainder:** a parameter that cannot reach its target is shown as "unknown" or with its real interval,
  never dropped silently. The product is finished when every parameter is either accepted or shown that way.

## What "done" means (the scoreboard)

Every layer has one number measured on real Michigan State video, never on simulation alone. A layer is done when its
number meets its target on games it was not tuned on.

| Layer | What it gives | Scoreboard number | Independent truth |
|---|---|---|---|
| L0 Capture and shots | Which frames are live main-camera play | Live-play recall and precision | Scorebug clock running; hand-checked sample |
| L1 Court registration | Pixel to court metres for every frame | Reprojection error of court lines, metres | Court geometry (named spots pack) |
| L2 Detection | Players, referees, ball, rim | Recall and precision per class | Hand-checked frames; ten players on court |
| L3 Tracking | One track per person through contact | Track purity and breaks per minute | Hand-checked clips; identity anchors |
| L4 Identity | Name on a track, or openly unknown | Wrong locked labels (target 0) and coverage | Jersey reads, lineups, hand-checked sample |
| L5 Ball | Ball position and holder | Holder agreement with play-by-play events | Shots, rebounds, turnovers in play-by-play |
| L6 Body | Pose and body measures in metres | Repeatability of each measure across games | Listed height; same player, different games |
| L7 Events | Screens, cuts, shots, turnovers | Agreement with Aldemir's labels and play-by-play | Gold labels; play-by-play |
| L8 State and value | Game state, possession value, win probability | Calibration against outcomes and markets | Results; market prices |

Position truth that already exists: the play-by-play gives a court location for every shot (3,675 located shots of
2025-26). The tracked shooter at the shot time must land on it. This is the first external check of L1 to L5 together.

## The measurement lab (far-fetched parameters)

Any parameter, however odd, enters through the same five gates, so "does shoe size matter" becomes a testable question
and not an opinion.

1. **Definition** in metres, seconds or degrees, with the frames it can be read from.
2. **Resolution budget**: pixels per centimetre at the distances we see, the error of one reading, and how many
   independent readings bring the error under the size of the effect we look for.
3. **Repeatability**: the same player measured in different games must agree within the stated error. A measure that
   fails this is not used, whatever it seems to show.
4. **Privacy check**: no face data, no skin, hair, race or health cues. Body geometry, kit, shoes and motion are allowed.
5. **Pre-registered test** of whether it relates to anything (shot quality, defence, injury-free outcomes are out of scope).

First candidates: standing reach, wingspan to height, stride length and frequency, jump height and landing time, shot
release height and angle, lateral push-off time, foot length (the shoe-size question), hand position at the catch.

## The movement fingerprint (added by Aldemir on 3 Dec 2026; was goal 9, parked during the freeze)

His reference: a tennis example where a player's strokes were measured against professionals. For each stroke type a
set of pose features was computed, shown as a heat map of players by features, and the one feature that explained the
weak forehand was named in plain numbers ("take-back out to the side is 0.80 torsos farther out than the pros").
"This is how I want to decipher certain movements and acts on players."

What that means here:

- **Unit of analysis:** one instance of one action by one player (a jump shot, a free throw, a closeout, a drive, a
  screen set, a box-out, a pass, a defensive slide), cut from the tracks by the movement grammar.
- **Features:** pose measured in body units (torso lengths, not pixels), at named moments of the action (set, dip,
  release, landing) and as timings between them. The design note is `docs/data/movement_fingerprint.md`.
- **Reference group:** the same action by a chosen group (teammates, a position, the league sample we hold, or the
  player's own earlier games).
- **Output 1, the heat map:** players by features for one action, each cell the distance from the reference in
  standard deviations, with the number of instances behind it.
- **Output 2, the explanation:** for one player and one action, the few features furthest from the reference, each
  stated in body units with its error, next to a stick figure of the player over the reference average.
- **Output 3, the link to outcomes:** whether a feature relates to the result of the action (make or miss, blow-by or
  stop), tested as a pre-registered hypothesis with games as the sampling unit.
- **Honesty rule:** a cell with too few instances, or a feature that fails the repeatability gate of the measurement
  lab, is shown as unknown, never as a colour.
- **Privacy:** pose and body geometry only; no face data and no skin, hair, race or health cues.

It depends on L3 (tracks), L4 (who it is), L6 (pose in metres) and L7 (which action, when). It is stream D.

## Architecture rules

- One contract between layers: every output row carries its error, its grade and the frames it came from.
- Every model choice is made by a bake-off on our own clips, with licence checked, never by reputation.
- The specification packs under `config/` are the contract. Code in `src/msu_alpha/` implements them; when code and
  pack disagree, the pack changes first, with a journal line.
- Nothing private in the repo: no video, frames, labels, licensed rows, player-level outputs or keys.

## Workstreams and who owns what

Each stream has one owning session and its own paths. A session edits only its own paths; shared files change through
one commit at a time. State lives in `coord/BOARD.md` (one dated row per finished piece) and in this table.

| Stream | Owner session | Paths | State |
|---|---|---|---|
| A Orchestration, requirements, markets, specification packs | lead (this document's author) | `coord/`, `docs/`, `config/`, `src/msu_alpha/markets/` | running |
| B Vision pipeline on real video: environment, L0 to L3 first run, bake-offs | msu-colab | `src/msu_alpha/vision/`, `tests/vision/`, `tools/vision/`, `results/vision/` | taken 4 Dec (msu-colab); M0 in progress |
| C Identity on real video (L4), built on the identity pack | lead until B has tracks | `src/msu_alpha/identity/` | after B |
| D Body, measurement lab and movement fingerprint (L6) | open | `src/msu_alpha/body/`, `src/msu_alpha/fingerprint/` | pose bake-off can start with B; the rest after B |
| E Play-by-play product: state fold, metrics, win probability, market comparison | lead | `src/msu_alpha/state/`, `src/msu_alpha/metrics/` | next |

## Milestones

| Milestone | Exit test |
|---|---|
| M0 First light | One two-minute live segment: players detected and tracked, court registered, overlay video and numbers produced, speed measured |
| M1 Shot check | Tracked shooter within 1.5 m of the play-by-play shot location on at least 80 % of located shots in two games |
| M2 Identity on video | Zero wrong locked labels on a hand-checked sample; coverage reported |
| M3 Whole game | A full game processed end to end with run records; state agrees with play-by-play |
| M4 Measurement lab | Three body measures pass the repeatability gate; first pre-registered test run |
| M5 Value | Possession value and win probability calibrated against outcomes and compared with market prices |
| M6 Fingerprint | For one action (the jump shot): heat map of players by pose features against a reference group, and one player's explanation in body units, on features that passed the repeatability gate |

## Operating rules

- Finish a piece (build, independent check, commit, push) before starting the next. Work in progress is committed with
  an honest message rather than left on disk.
- Checks run on a different model from the builder.
- Machine: 18 GB memory, about 16 GB free disk. One heavy job at a time; large model runs go to a GPU in the cloud.
- Usage limits have stopped work four times. Every job must be resumable from the repo and the private work folder.
