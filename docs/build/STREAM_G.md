# Stream G: player profiles and the shot-type list

Version 0.1, 4 Dec 2026. Read `docs/build/MISSION.md` first ("Player profiles"). Contracts: `config/player_profiles.yaml`
0.1.0 and `config/movement_grammar/shot_types.yaml` 0.1.0. Code: `src/msu_alpha/profiles/`. Tests: `tests/profiles/`
(103 pass; 6 read the private folder and are skipped without it). Counts: `results/profiles/`. Filled profiles are
private, in `~/MSU-Alpha-3-private/data/profiles/`. The repo holds no name, id, row or quoted sentence.
Rebuild: `PYTHONPATH=src ~/MSU-Alpha-3-private/venv-product/bin/python tools/profiles/build_profiles.py --through 2026-12-04`
(14 s; two runs give the same files; nothing reads the order of rows inside a clock second).

## 1. The profile schema in short

One profile per player and season, 39 fields in six groups. Every field has a definition, a unit, a source class, a
verification and a privacy class. Every published value is stored with url, date, exact wording and a grade.

| Group | Fields | Source | State |
|---|---|---|---|
| Identity | project id (ESPN), provider id, name, team, season, number | held roster, feed, official page | filled |
| Listed | height, weight, position, class, shooting hand | official roster page, then held roster, then public registry | filled for Michigan State; hand empty |
| Body, published | wingspan, standing reach, hand length and width, barefoot height, shoe size as stated | combine, school release, named outlet | only where published |
| Kit per game | shoe model, shoe colour, headband, tights | video, per game | not read yet |
| Shooting, counted | attempts and makes by value, by court region (the 18 regions of the named-spots pack), by level-1 type, by the feed's finer word, assisted or not, free throws, stated distance | held play-by-play | filled |
| Video slots | release height, release point offset, shooting pocket, set-point height, base width and stagger, release time, level-2 shot mix | video layers | "not measured yet" |

Video slots use the units of `MEASUREMENT_LAB.md` section 7 (over stature; torso lengths; seconds).

**Hard exclusions**, written in the pack and held by `tests/profiles/test_privacy.py`, by the builder and by the
loader: no face images or face data, no skin colour, no hair type or hairstyle, no race or ethnicity, no health or
injury data, no birth date; also no tattoos and no protective equipment (decision of 11 Nov 2026). A profile key
that starts like one of 27 forbidden words is refused at any depth, as is a stored wording that mentions one. The
held roster's birth-date and hometown keys are never copied (tested).

## 2. Coverage found (counts only)

Held play-by-play, pull folders 2026-10-18 to 2026-12-04: 568 games, 88,827 shot rows = 66,607 field-goal attempts
(63,728 with a court location, 95.7 %) + 22,220 free throws. 23 rows have no shooter id and are credited to nobody.
Profiles: 3,225 (2,775 distinct players): Michigan State 30 (15 + 15; 21 players), others 3,195 (2,754 players).
By field-goal attempts: 0: 40, 1 to 19: 2,682, 20 to 49: 256, 50 to 99: 105, 100 to 199: 65, 200 or more: 77.

| Field | Michigan State (of 30) | Others (of 3,195) |
|---|---|---|
| Provider id; counted shooting | 30; 29 (one rostered player has no shot row) | 3,195; 3,195 |
| Counted shooting with the finer feed word | 29 | 2,162 |
| Project id, number, height, weight, position, class | 30 each | 0 |
| Wingspan; standing reach; barefoot height | 6 (4 players); 3 (2 players); 2 (1 player) | 0 |
| Shooting hand, hand length, hand width, shoe size | 0 | 0 |
| Kit per game, video slots | 0 | 0 |

Checks that passed: the counted attempts, makes, threes and free throws of Michigan State equal the official player
box for 14 of 14 players over the 35 games of 2025-26; the held roster and the official page list the same fifteen
players in both seasons; every located shot falls in exactly one region, equal to the reference evaluator.
Found on the way: 4 games whose feed puts every shot row on one team (they had put 41 profiles on a wrong team; a
team now comes from the roster, else from a vote of games; 19 profiles have no team); 9 class-year disagreements
between the official page and the public registry; 66 attempts whose value disagrees with the three-point line.
Published body measures by grade: 3 values from the 2026 draft combine table as an outlet reproduces it (one
player); 1 wingspan stated by the school in a signing-day release; 3 values from a beat article that does not say
who measured (two freshmen; lowest grade, kept and marked).

## 3. The shot-type list

**Level 1, from the feed (99 % tier).** Five core types by the feed's play type, on every held shot row:

| Core type | jump shot (27,911 threes, 15,730 twos) | layup | dunk | tip | free throw |
|---|---|---|---|---|---|
| Rows | 43,641 | 18,514 | 2,803 | 1,649 | 22,220 |
| Makes | 15,569 | 10,697 | 2,500 | 1,031 | 16,393 |

The feed has two text forms. 169 games have the short form (core type only). 399 games have the long form, which
adds a distance in feet and often one more word. Thirteen detail values on those 61,676 rows: plain jump shot 23,461,
pull-up 2,461, floating 1,599, turnaround 1,058, step-back 1,002, hook 985, plain layup 8,183, driving layup 4,624,
plain dunk 1,532, alley-oop dunk 414, tip-in layup 1,025, tip-in dunk 112, free throw 15,220. All 29 distinct
descriptions are in the pack with counts; none is unmapped. A plain value means the scorer added no word, so a
detail word is a positive hint only. The scorer software also has fadeaway, reverse layup and euro step; the held
text never uses them. Feed against location: 628 of 41,820 located jump shots lie in the restricted area and 77 of
17,706 located layups lie beyond 3 m.

**Level 2, from video (95 % tier).** Three one-of labels per shot: type, footwork, hand.

- Type, by a fixed decision order (the first test that passes names it), 19 values: free throw, alley-oop, tip-in,
  putback, dunk, hook (jump hook, running hook, post hook), reverse layup, finger roll, scoop, layup, floater or
  runner, turnaround, fadeaway, step-back, side-step, pull-up, catch-and-shoot, held jumper, unknown.
- Footwork, 10 values: airborne, euro-step, step-through, drop step, spin, hop, one-two, set feet, stride, unresolved.
- Hand: left, right, both, unknown. Attributes keep what the order hides (off the dribble, fade, rotation, bank).

Each type has a definition from pose, ball and track signals at named moments (gather, dip, set point, take-off,
release, apex, landing, rim frame), what sets it apart from its nearest neighbours, the video it needs (V1 = 720p at
30; V2 = 59.94; V3 = 1080p or a close-up) and the fingerprint features that attach to it. Catch-and-shoot, pull-up
and held jumper stay the items of `ball_actions.yaml`; thresholds already in `config/vocab/actions_extra.yaml` are
referenced, not restated (a test holds them equal). Most types read from V1; tip-in against putback and hop against
one-two want V2; finger roll, scoop, one or two hands on a dunk, and the hand want V3.
Public lists compared (in the pack, with urls): the scorer-software feed's sub types, a commercial play-by-play's
shot types, an encyclopedia's definitions. None gives a test a camera can run; all put release, creation and footwork in one field.

## 4. Training plan
1. Every held shot row has a level-1 label, a clock second, a shooter and (95.7 %) a location, at no labelling cost.
2. The reasoning engine places each row on the video clock; a clip runs from 3 s before to 2 s after the release.
3. A level-1 classifier on moment features is trained on development games and scored against the feed on held-out games.
4. The feed is the label of record for level 1; disagreements go to a review queue, which measures the feed's own error.
5. The long text gives positive weak labels for seven level-2 types: pre-training and candidate search, never truth.
6. Level 2 needs about 400 owner-confirmed clips, 20 or more per type, drawn by the labelling plan of `config/gold_v1`.
7. The rules run first as written; their confusion table says which numbers to tune and which types need V2 or V3.
8. Then a learned level-2 model: rule outputs and moment features in, confirmed labels as targets.
9. Tuning uses development games only; the quality ladder repeats the score at 720p and 30 frames a second.
10. A type that misses its target is shown as unknown or with its real interval; its shots keep their level-1 label.

## 5. What could not be found, and what is open
- **Shoe size: 0 published.** One search across the roster found no statement by a player, the school or an outlet.
- **Shooting hand: 0 published** (the roster pages print none; video will give it). **Hand length and width: 0.**
- **Wingspan: 4 of 21 players; standing reach: 2.** Nothing reliable for the other 17. Three candidates were rejected
  after reading the page itself: values that belong to a player of the same surname at another school, a wingspan
  a search summary gave to a second freshman that the release does not state, and an uncited prospect page.
- **Web traffic:** 23 requests (4 for the two roster pages, 10 searches and 5 page reads for measures, 1 search and
  3 page reads for the public shot-type lists), one at a time, no login, a generic client.
- **Opponents** have the counted profile only, keyed by the provider id. **Not included:** the pull folder
  2026-12-05, which was being written during this build.
- **No profile is split-aware yet.** The builder takes a list of games to leave out; a prior used by a model that is
  scored on held-out games must be built with it.

Open questions are in the two packs (G-Q1 to G-Q3, ST-Q1 to ST-Q4). The lead added the ownership entries on 4 Dec
(`ownership.yaml` 0.1.4, `ball_actions.yaml` 0.1.10): kinds `shot_type`, `footwork` and `shot_hand`, owned by `ball_actions`,
and the concept `shot_family`. They are listed under `ownership_entries` of the shot-type list.
