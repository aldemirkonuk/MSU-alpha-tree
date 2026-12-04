# Gold-v1 labelling guide (draft)

Date: 2026-12-04. Pack version 0.1.1, guide version draft-2. Status: draft for the owner's review (phase gate P0.9, labelling guide). No chapter counts until he has read it and it has a version without "draft" (R-HR-15).

This page is generated from `config/gold_v1/guide.yaml` and the set records `config/gold_v1/sets_*.yaml` by `tools/specgen/gold/gen_doc.py` (prose from `tools/specgen/gold/guide_template.md`). Do not edit it by hand: correct the YAML and run the script. The plan behind it (how many labels, why, in which order) is `docs/data/gold_v1_plan.md`.

## 0. What this page is

The rules a labeller follows, one chapter per label set. What one label is, its fields, its sample and its checks are read from the set records (config/gold_v1/sets_*.yaml) when the page is generated. This file adds what the records do not hold: the general rules, the anchor frame of every time label, and per chapter the rules, the edge cases, examples in words and the points the owner must confirm. No broadcast frame, no game and no player is named anywhere in it.

The general rules are the owner's own rules from his turnover review of 24 Oct 2026, made general. His notes and the rule research behind the turnover chapter are private; this file holds the rules, not the cases.

How to review it. Read sections 1 to 4 once. Then read a chapter when its set is about to open; the chapters stand in the order of labelling. There are 33 chapters and 32 points marked "for you to confirm". A chapter counts from the moment you have confirmed or corrected its points; from then on every label row cites the guide version. When a case comes up that no rule decides, mark the item unsure, and the case becomes an edge case of the next guide version.

Texts taken from the set records say "he" and "the owner"; they mean you, the labeller. Units are seconds, metres and frames. Games appear by code only.

## 1. General rules

These are your own rules from the turnover review, made general. Each chapter cites them by id.

| Id | Rule | What it says | From | Applies to |
|---|---|---|---|---|
| GP-01 | Control first | Decide who controls the ball before anything else. A ball no team has controlled yet (a jump ball, a rebound in the air, a rebound that is tapped) cannot be lost and cannot be passed. A fumble, a tipped pass and a muffed catch are different: the team that had the ball still has team control until an opponent secures it or the ball is dead (NCAA rule 4-9), so that ball can be lost. Every event label hangs on this. | his rule 1 | every event, state and possession label |
| GP-02 | Offense and defense for every sequence | Set the team with the ball first and read every other field from it. A foul, a screen or a cut on the wrong team is a wrong label however good the rest is. | his rule 2 | every label that names a team or a role |
| GP-03 | What was seen and what is credited are two fields | Store what happened on the film (who touched the ball first, who ended with it) apart from what the official rule credits. Never fold the two into one field. | his rules 3 and 9 | turnovers, rebounds, assists, calls |
| GP-04 | The actor apart from the charge | Who did it and who is charged with it are separate fields. An offensive foul has a fouler. The turnover it causes has a charged player. They are often the same and are still stored twice. | his rule 4 | turnovers, calls |
| GP-05 | Live main-camera footage only | Replays, slow motion, review-centre and studio pictures are never labelled. A clip that shows only a replay is returned as misaligned. A replay may be watched to understand a play, and the frames are then marked on the live footage. | his rule 5 | every label |
| GP-06 | The final ruling | After a review the label follows the final ruling. An event that was waved off is not an event. | his rule 6 | events, makes, calls, turnovers |
| GP-07 | One event, one item | The same event shown twice is one item. The item with the better clip is kept and the other is marked as its duplicate. | his rule 7 | every item list built from more than one source |
| GP-08 | See the outcome before you label | A clip must run 1 to 2 s past the event, long enough to see who ends with the ball or what the action led to. Extend any window. If the outcome is still not on the clip, return it as too short. Never guess the outcome. | his rule 8 | every clip label |
| GP-09 | Unsure is an answer | When the rule or the picture does not decide the case, mark the item unsure and say why in one line. Unsure items are left out of gold and counted. A reason that comes up twice becomes an edge case of this guide. | his question marks in the review | every label |
| GP-10 | Vague items get a full second look | An item that rests on a caption alone, or on a clip whose time is off, is redone in full with the questions written out. It is never settled from the first look. | his rule 10 | items without a play-by-play row |
| GP-11 | The official record is not labelled again | What the box score and the play-by-play record (that a basket was made, who is charged a foul) is taken from them. A label adds only what the record does not hold, such as the frame, the place and what was seen. Where the film and the record differ, both are stored and the rule that decided is named. | core principle P7 | every label beside an official row |
| GP-12 | Players by number, never by face | A player is named by team and jersey number, picked from the roster list of that game. No face is used, cropped or stored. No label describes health, injury or race. | owner decision OD-GL-5; his rule 11 (names are picked, not typed) | every label that names a person |
| GP-13 | Not visible is not a guess | A field whose answer is not on the picture is keyed not visible (or unseen, unread, as the field says). It is never filled from what usually happens. | the records' exclusions | every field |
| GP-14 | Nothing shown that could pull the label | The tool shows a proposal only for label types on which the session was measured against him, blind, on at least 30 items and passed. For every other field he labels first, and the session's guess is used afterwards as a list of items to look at again. This holds for old items too: the session-resolved items of gold v0 are shown without the session's resolution. | owner decision OD-GL-1; the blind pilots of 11 Nov 2026 | every label |

## 2. How to mark

**Frame marks.**

- A time label is a frame index of the file. Step frame by frame to it; do not stop the running video and take that frame.
- A hand mark is good to 1 frame. Where a row asks 2 or 3 frames, the mark is made twice, blind, and both marks are kept.
- Mark the anchor frame of the table below, not the frame on which the event looks clearest.
- If the anchor frame is hidden (a body in front, motion blur over three frames or more), mark the first frame on which it is sure and key the item as hidden for the frames before.

**Boxes and clicks.**

- A box is drawn by four clicks on the outermost points of the person (top, bottom, left, right). It holds every visible part of the body and nothing of a hidden part.
- A ground point is the point on the floor between the feet. For a player in the air it is the point under the body and the airborne key is set.
- A court landmark is clicked on the painted line crossing itself, at the outer edge of the paint, and is given its name. A landmark hidden by a player or a graphic is skipped, never placed by eye.

**Numbers and names.**

- A player is picked from the roster list the tool offers. If the number cannot be read anywhere in the clip, key unread.
- A number read on a close-up or a replay does not count as read on live play.

**What the tool shows.**

- Official rows (play-by-play) may be shown as the claim to check. They are never the label of a time or a place.
- A machine reading (the clock on the scorebug) may be shown and confirmed.
- A value from the system under test is never shown.

**Sessions.**

- Keep one label type per sitting where possible. The seconds of every item are stored; a long pause is cut out.
- About one item in twenty comes back blind after a week or more. Label it as if new.
- An item the consistency checks reject comes back first, with the check named.

**Clip windows.**

- the reviewer can extend any window
- replay and review-centre footage is never labelled (his rule 5); a clip that shows only a replay is returned as misaligned
- the label follows the final ruling after a review (his rule 6)

## 3. The frame that stands for an event

Every time label is one of these frames. Mark this frame, not the one on which the event looks clearest.

| Event | The frame that is marked | Source |
|---|---|---|
| make | the first frame on which the centre of the ball is below the ring plane | decision K07; set GS-STA-03 |
| release | the first frame on which the ball is separated from the hands (shot, pass, free throw, throw-in): t_rel of config/named_spots.yaml, one anchor for every pack. Draft 1 said the last frame a hand is on the ball, one frame earlier | set GS-VIS-08 |
| catch | the first frame on which the receiver controls the ball | set GS-VIS-08 |
| rebound | the first frame of control by the rebounder | set GS-STA-02 |
| whistle | the onset of the sound on the sound picture, to 0.01 s | set GS-STA-05 |
| foul violation timeout | the whistle onset; the contact frame is a second mark where a row asks it | sets GS-STA-02 and GS-STA-05 |
| clock tick | the frame on which the shown digit changes | set GS-STA-01 |
| clock start | the frame of the touch that starts the clock | requirement R-SR-17; set GS-STA-01 |
| bug change | the first frame on which the scorebug field shows the new value | set GS-STA-02 |
| state change | the first frame of the new state | set GS-STA-04 |
| step on | the frame on which the first new player crosses the boundary line | set GS-STA-08 |
| secure | the first frame of a hold that lasts (the new team has the ball and keeps it) | set GS-TAC-09 |
| movement onset | the frame on which the player starts to go (the first frame of the push-off) | sets GS-TAC-03 and GS-TAC-07 |
| drive start | the frame of the first dribble of the drive | set GS-TAC-04 |
| line crossing | the first frame on which a foot is on or past the line | set GS-TAC-13 |
| screen moment | the frame on which the user passes closest to the screener while the user's defender is at the screen (the grammar's t_s). An unused screen: the first frame on which the user's defender makes contact with the standing screener. A hand-off: the frame on which the giver is nearest the receiver's defender. A slip or a ghost: the frame on which the screener is nearest the user's defender before he leaves | set GS-TAC-02, attribute pass; config/movement_grammar/screens.yaml screen_window (to confirm) |

## 4. What is stored with a label, and what happens to it

Stored with every label: `set_id`, `set_version`, `item_id`, `game_code`, `labeller`, `labelled_at`, `tool_version`, `guide_version`, `model_version`, `source`, `confirmed_by`, `confirmed_at`, `status`, `inclusion_probability`, `stratum`, `seconds_spent`.

A label has a source (owner, session_prelabel_owner_confirmed, session_prelabel_owner_corrected, session_unconfirmed) and a status (draft, confirmed, quarantined, unsure, excluded, frozen). Only a label you made or confirmed is gold.

**When a label fails a check.**

- A label that fails a check is quarantined: it is not gold and no test reads it.
- It returns to the owner with the failed check. A corrected label is a new row; the old one stays in the history.
- An item he cannot decide is marked unsure and excluded. Excluded items are counted per stratum in the exclusion report.
- A stratum that loses more than excluded_share_max of its items is marked incomplete, and its number is reported without a pass or fail.

**When two labels of one item disagree.**

- A disagreement between a label and its re-show: he sees both, unmarked and in random order, with the rule of the guide beside them, and decides. The decision is the gold label; both earlier labels stay in the history.
- If the guide has no rule for the case, the guide gets the edge case and a new version, and every gold item of that class labelled under the old version is queued again.
- A disagreement between his label and the session's blind label is shown to him once as "look again". His answer stands; the session's label never wins.
- A label type whose self-agreement falls below self_agreement_min is paused (R-HR-06): no new item of that type counts until the guide is fixed and the re-show passes.

**The checks the session runs on every batch.** An item that fails one comes back to the head of your queue with the check named.

| Id | Name | What is checked |
|---|---|---|
| CC-01 | five per team | never more than five players of one team on the court in one frame; exactly five when all ten are in view |
| CC-02 | one ball | at most one ball box per frame and one holder per instant |
| CC-03 | numbers on the roster | every jersey number and every player id is on the roster of that team and game, and on the court by the play-by-play lineup at that time (substitution windows allow both players) |
| CC-04 | one place per player | no player id on two boxes of one frame; no track that holds two ids |
| CC-05 | clock monotone | the game clock never rises inside a period and never moves while marked stopped; the shot clock is at most 30 and resets only to 30 or 20 |
| CC-06 | ticks one second apart | while the clock runs, tick frames are one second apart to +-1 frame at the file's frame rate |
| CC-07 | legal transitions | every labelled change of state is a transition of config/state_machine.yaml from the state before it |
| CC-08 | named-spot membership | a point labelled with a spot lies inside that spot of config/named_spots.yaml; a floor point lies on its landmark to quality_control point agreement |
| CC-09 | event order | release before make, pass start before catch, screen set before its use, start before end; every time lies inside its clip window |
| CC-10 | official counts | per game and team, labelled makes, fouls, turnovers and substitutions equal the box score and play-by-play; a difference is listed, never forced |
| CC-11 | no duplicates | the same event twice is one item (his rule 7); two tags of one screen within 1.0 s with the same screener and user are flagged |
| CC-12 | live main camera only | no label lies inside a replay, slow-motion or non-main-camera segment unless the set says so |

## 5. The chapters

| Chapter | Set | Label | Order | Tool | Hours | Points to confirm |
|---|---|---|---|---|---|---|
| 1 | GS-VIS-09 | Floor points and court mapping error | 1 | cvat | 3.56 | 1 |
| 2 | GS-VIS-01 | Person boxes and non-player exclusion | 2 | cvat | 9.52 | 1 |
| 3 | GS-VIS-10 | Track clips for tracking scores | 3 | review tool | 1.77 | 0 |
| 4 | GS-TAC-12 | Named-spot checks on film | 4 | review tool | 1.24 | 1 |
| 5 | GS-TAC-01 | Turnovers (gold v0 into v1) | 5 | review tool | 1.40 | 2 |
| 6 | GS-VIS-05 | Jersey numbers and the readable share | 6 | cvat | 6.29 | 1 |
| 7 | GS-STA-08 | Substitution times and lineups from video | 7 | review tool | 2.03 | 1 |
| 8 | GS-VIS-02 | Orientation slices and torso facing | 8 | cvat | 4.36 | 1 |
| 9 | GS-VIS-03 | Team labels by jersey pairing | 9 | cvat | 1.18 | 0 |
| 10 | GS-VIS-04 | Identity player-frames | 10 | cvat | 7.89 | 1 |
| 11 | GS-VIS-07 | Ball on sampled frames | 11 | review tool | 1.31 | 0 |
| 12 | GS-VIS-08 | Ball event times, touches and rim contact | 12 | review tool | 5.11 | 0 |
| 13 | GS-STA-01 | Game clock and scorebug | 13 | review tool | 7.44 | 1 |
| 14 | GS-STA-03 | Make frames | 14 | review tool | 0.95 | 1 |
| 15 | GS-STA-02 | Timing instants, play-by-play alignment and scorebug lag | 15 | review tool | 2.28 | 1 |
| 16 | GS-STA-04 | Ball-control state, possessions and frontcourt status | 16 | review tool | 3.13 | 1 |
| 17 | GS-VIS-11 | Camera shot type, replays and stat graphics | 17 | review tool | 5.73 | 1 |
| 18 | GS-STA-05 | Whistles, call latency and audio events | 18 | review tool | 3.57 | 1 |
| 19 | GS-TAC-02 | Screens (atomic tags) | 19 | review tool | 14.92 | 3 |
| 20 | GS-TAC-08 | Scheme state per possession (the possession census) | 20 | review tool | 3.62 | 2 |
| 21 | GS-STA-07 | Restarts, free throws, throw-ins and out-of-bounds plays | 21 | review tool | 4.13 | 1 |
| 22 | GS-STA-06 | Officials, signals and calls | 22 | review tool | 3.64 | 1 |
| 23 | GS-TAC-04 | Ball actions (passes, drives, shots, dribble moves) | 23 | review tool | 3.87 | 1 |
| 24 | GS-TAC-03 | Cuts and movement primitives | 24 | review tool | 6.56 | 1 |
| 25 | GS-TAC-09 | Transition phases, numbers and roles | 25 | review tool | 4.19 | 1 |
| 26 | GS-TAC-07 | Matchups, help, switches and closeouts | 26 | review tool | 3.83 | 1 |
| 27 | GS-TAC-06 | Post touches, seals and post defense | 27 | review tool | 0.86 | 0 |
| 28 | GS-TAC-10 | Sets, alignments and systems | 28 | review tool | 2.76 | 1 |
| 29 | GS-TAC-11 | How a chance starts (advance, first pass, first action, matchups) | 29 | review tool | 2.70 | 1 |
| 30 | GS-TAC-05 | Footwork, contests, rebounds and hustle | 30 | review tool | 3.09 | 1 |
| 31 | GS-TAC-13 | Rated decisions and doubled timing marks | 31 | review tool | 2.38 | 1 |
| 32 | GS-TAC-14 | Coach reactions, conduct gestures, bench counts | 32 | review tool | 0.98 | 1 |
| 33 | GS-VIS-06 | Appearance card items | 33 | review tool | 0.21 | 1 |

## Chapter 1. Floor points and court mapping error (GS-VIS-09)

Order 1 of 33. Guide version draft-2. Tool: cvat. 1,365 work items, 3.56 h in all.

**What one label is.** Clicked points on a still. First, six painted court landmarks, each with its name: their true place on the court is known from the court file, so they give the mapping error of that frame with no further truth. Second, the ground point of every on-court player: mapped through the six landmarks it is the player's true floor position, to about 0.1 m. The frames are the first 294 gold frames. On the same stills the two edges of every rim in view are clicked: the build scores the rim as a detection class and nothing else in gold marks it in the image. Three small parts serve single rows: which feet are on the floor, the head coach's ground point, and a hand estimate of where each secondary camera stands.

**Rule and grammar references.** config/named_spots.yaml (court lines and regions); docs/data/court_constants_check.md; requirements R-CG-03 and R-CG-04.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| landmark frames | 294 | 18 | six named clicks per frame |
| ground points | 294 | 10.5 | ten clicks per frame with the airborne key where needed |
| grounded feet | 226 | 1.5 | one key per foot |
| rim marks | 294 | 3.3 | the count of rims in view, then two clicks per rim: its left and its right edge |
| coach points | 156 | 3 | one click and a team key |
| coach clips | 86 | 10 | one key after a 5 s clip |
| secondary cameras | 15 | 120 | mark the camera on the venue plan from three stills |

**Rules.**

1. Click six painted landmarks, each by the name the tool asks for, and spread them over the picture. Six landmarks on one line or in one corner do not pin the mapping.
2. Click a landmark on the outer edge of the paint where two lines meet. Zoom in until the crossing fills the view.
3. Then click the ground point of every on-court player. For a player in the air click under his body and set the airborne key.
4. For the grounded-foot part key each foot of the two marked players as on the floor or off it. A toe that still touches counts as on the floor.

**Edge cases.**

- A landmark is behind a player or a graphic. Skip it and take another; never place it by eye (GP-13).
- Fewer than six landmarks can be seen. Reject the still with the key for that.
- A sponsor logo or a second court marking (a volleyball line) lies near a landmark. Use the basketball line only.
- The six landmarks do not fit one plane to 0.10 m. The tool says so and the frame is set aside. Do not move clicks to make it fit.
- A player straddles a line. The ground point is still the point between his feet.

**Examples, in words.**

- A half-court view from the main camera. The two lane corners on the baseline, the two ends of the free-throw line, the top of the three-point arc and the near corner of the court give a good spread.
- A shooter at the top of his jump. Ground point under his hips, airborne key set, both feet keyed off the floor.

**Skip.**

- replay, slow-motion and non-main-camera stills
- landmarks hidden by a player or a graphic: never guessed
- frames whose six landmarks do not fit one plane to 0.10 m: quarantined and counted
- the hold game G04

**What the tool shows.** Shown to you: session: none; the tool asks for landmarks by name. Condition: no point is pre-filled. Proposed landmarks open only after a blind pilot of at least 30 frames with a median distance to his clicks of 0.10 m or less. Never shown: a landmark or a ground point from the court mapping or the detector under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  |  |
| `point_kind` | class | landmark, player_ground_point, coach_ground_point, camera_centre, rim_edge |  |
| `rim_in_view` | int |  | how many rims the still shows: 0, 1 or 2; keyed before the clicks |
| `rim_left_edge` | two numbers (pixel) |  | the leftmost point of the ring in the image; with the right edge it gives the centre and the width of the rim |
| `rim_right_edge` | two numbers (pixel) |  |  |
| `image_point` | two numbers (pixel) |  |  |
| `landmark` | class | baseline_sideline_corner, lane_baseline_corner, lane_free_throw_corner, free_throw_line_centre, three_point_baseline_junction, three_point_top, centre_circle_sideline_side, centre_line_sideline_junction, restricted_area_end, rim_ground_point | with the side (near, far) and the court end; court coordinates in metres are computed from config/court_ncaa_men.yaml |
| `court_xy_m` | two numbers (m) |  | derived: the landmark's coordinates, or the ground point mapped through the frame's six landmarks |
| `court_zone` | class | paint, mid_range, corner_three, above_the_break_three, backcourt | derived from court_xy_m; the zone of the coverage rows |
| `airborne` | bool |  | player ground points: the click is under the body, both feet are off the floor |
| `left_foot_grounded` | bool |  | on two random players per frame of the grounded-foot part |
| `right_foot_grounded` | bool |  |  |
| `in_coaching_box` | bool |  | coach clips only |
| `camera_pose` | class | half_court_left, half_court_right, midcourt_pan, tight_zoom | keyed per frame; a stratum after the fact |
| `hand_residual_m` | number (m) |  | derived: how far the six landmarks are from one plane mapping; a frame above 0.10 m is quarantined (CC-08) |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |

**How the label is checked.** Agreement: point: median distance in metres on the court between the first click and the re-click of the same landmark or player (at most 0.1 m); class: Cohen's kappa of the foot keys and of the in-or-out label (at least 0.8). Checks that send an item back: CC-01 (five per team), CC-08 (named-spot membership), CC-12 (live main camera only).

**For you to confirm.**

- The ten landmark names of the tool (court_landmark list). Say if a painted mark you use on film is missing.

## Chapter 2. Person boxes and non-player exclusion (GS-VIS-01)

Order 2 of 33. Guide version draft-2. Tool: cvat. 5,592 work items, 9.52 h in all.

**What one label is.** Where the on-court players are on a still, and what must never be taken for one. On each gold frame of the set (stage 1: the first 367 of the list; stage 2: the other 368) the sampler names one team (home or away, in turn). The owner draws a box around each on-court player of that team, by four extreme clicks, and clicks the ground point of each on-court player of the other team, so that every player of the frame is known. Two small parts add the cases the gate rows name: people who are not players but stand on the floor during a dead ball (mascot, cheer, band, staff, trainer), and broadcast graphics that show a person. One label is one box, one ground point or one graphic rectangle.

**Rule and grammar references.** requirements R-DT-01, R-DT-02 and R-DT-17; config/state_machine.yaml (dimension camera_shot_type).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| boxes of the designated team | 1,833 | 7 | stage 1, frames 1-367: four extreme clicks per box |
| boxes of the designated team, stage 2 | 1,840 | 7 | frames 368-735: four extreme clicks per box |
| ground points of the other team | 73 | 6 | stage 1: five clicks on each of frames 295-367 |
| ground points of the other team, stage 2 | 368 | 6 | five clicks on each of frames 368-735 |
| count and phase keys | 367 | 3 | stage 1: players in view and frame kind, once per frame |
| count and phase keys, stage 2 | 368 | 3 | players in view and frame kind, once per frame |
| dead-ball boxes | 270 | 7 | boxes of non-players on the floor |
| graphic rectangles | 149 | 7 | one rectangle per graphic |
| dead-ball and graphic stills opened | 194 | 3 | 45 dead-ball stills and 149 graphic stills |
| rejected draws | 65 | 1.5 | stage 1: stills of the list that are not main-camera play, on frames 1-367 |
| rejected draws, stage 2 | 65 | 1.5 | stills of the list that are not main-camera play, on frames 368-735 |

**Rules.**

1. Before any mark, key how many on-court players you see in the still. The count is the check on the marks that follow.
2. Draw a box round every on-court player of the team the tool names, by four clicks on his outermost points. Click the ground point of every on-court player of the other team.
3. A box holds every visible part of the player, including a raised arm, and no guess at a hidden part.
4. On the dead-ball stills box the people on the floor who are not players (mascot, cheer, band, staff, trainer) and give each a class. On the graphic stills draw one rectangle round each graphic that shows a person.

**Edge cases.**

- A still that is a replay, a close-up or any picture other than the main camera. Reject it with the one key.
- A player is cut by the edge of the picture. Box what is in the picture.
- Two players overlap. Each gets his own box over what can be seen of him; the boxes may overlap.
- A player stands out of bounds waiting to throw the ball in. He is an on-court player.
- A player on the bench side steps one foot onto the floor during play. He is a bench player; no box on a live-play still.

**Examples, in words.**

- A half-court set with all ten in view and the tool names the home team. Key ten, draw five boxes, click five ground points.
- A timeout with a mascot at centre court and two staff wiping the floor. Three boxes with their classes; none is a player.

**Skip.**

- replay, slow-motion and non-main-camera stills: rejected at the draw with one key
- timeouts and intermissions, except for the dead-ball part
- the crowd and the bench outside the playing surface: no box; a detection there is a non-player by the matching rule
- the hold game G04

**What the tool shows.** Shown to you: session: proposes the stills, the candidate dead-ball stretches and the candidate graphics. Boxes may be proposed by a public person detector, by inference only, once it has passed the pilot (OQ-V2, accepted 3 Dec 2026; the build freeze that forbade running a detector was lifted the same day). Condition: a blind pilot on at least 30 frames of stage 1: 0 missed players and at least 0.90 of the proposed boxes at intersection over union 0.7 against his (protocol.pre_label_policy). Until then he draws every box. The count key (players_in_view) is always made before any box is shown. Never shown: a box from the system under test, or from a detector that shares its weights or was chosen by a bake-off on these games; a box shown before he has keyed how many players he sees.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  | frame index of the file; video time is stored beside it |
| `frame_kind` | class | live_play, restart_set_up, dead_ball_floor, graphic_overlay |  |
| `mark_kind` | class | box, ground_point, graphic_region |  |
| `box` | four numbers (pixel) |  | left, top, right, bottom. The box holds every visible part of the person; a hidden part is not guessed |
| `ground_point` | two numbers (pixel) |  | the point on the floor between the feet, or under the body when airborne |
| `person_class` | class | on_court_player, referee, bench_player, coach, other | R-DT-02 names the five classes |
| `team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `designated_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) | the team the sampler named for boxes on this frame |
| `players_in_view` | int |  | on-court players he counts in the frame, keyed before any mark is made; the marks must add up to it |
| `graphic_has_person_image` | bool |  | graphic rectangles only. The rectangle is stored, never a crop of it (OD-GL-5) |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |

**How the label is checked.** Agreement: box: share of re-shown boxes with intersection over union at or above 0.7 against the first box (at least 0.95); count: share of re-shown frames with the same number of on-court players (at least 0.95). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-12 (live main camera only).

**For you to confirm.**

- A raised arm is inside the box. Confirm; the published tracking sets differ on this.

## Chapter 3. Track clips for tracking scores (GS-VIS-10)

Order 3 of 33. Guide version draft-2. Tool: review tool. 787 work items, 1.77 h in all.

**What one label is.** A clip is 30 s of main-camera play in which every on-court player has a hand-verified track: a box on each frame and one id from entry to exit, checked through every encounter. Tracking scores are means over such clips, and they are the only L3 truth of the build (track purity, breaks per minute). The 25 clips carry their own tracks: this set does not wait for the dense identity set. They lie inside the dense blocks of the three core games, so that GS-VIS-04, if it is labelled, takes these tracks as they are. Three things are added: a check of box tightness, court landmarks once a second on five clips, for the score that also asks where a player stands, and 49 runs of one player between two painted lines with both crossing frames. A run over a known distance in a marked time is the only speed and distance truth one camera gives.

**Rule and grammar references.** requirements R-DT-04 and R-VA-04; config/identity_pack.yaml (gold_sample).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| track starts | 250 | 4 | the ten players at the start of each of the 25 clips: one roster pick per track |
| track encounter checks | 150 | 6 | one look per encounter that the two tracks did not trade places: 12.5 minutes x 12 per live minute |
| box audit | 188 | 3 | look at a key-frame box and redraw it if loose |
| landmark frames of the game-state clips | 150 | 18 | six named landmarks once a second on five clips of 30 s |
| line crossings | 49 | 25 | a run found in a break, two stepped frames, one pick of the two lines |

**Rules.**

1. The tracks are those of the identity chapter. Here each audited key-frame box is looked at once and redrawn if it is loose.
2. A box is loose when a visible part of the player is outside it, or when one of its four edges lies more than about a hand outside the outermost visible point of the player on that side. Empty corners are normal: a box drawn from the four outermost points of a shooter with his arm up has them.
3. On the five game-state clips click the six landmarks once a second, as in the floor-point chapter.

**Edge cases.**

- A clip is cut by a camera change before 10 s. It is dropped.
- A player half hidden behind another. The box holds what can be seen.

**Examples, in words.**

- A key-frame box cuts off a shooting arm. Redraw it to the fingertips.

**Skip.**

- clips cut short by a camera cut before 10 s
- referees and bench: players only, as the published basketball tracking sets
- runs on which a line is hidden or out of frame at the crossing
- the hold game G04

**What the tool shows.** Shown to you: session: boxes and tracks of the 25 clips, proposed from key frames it has stepped through; the roster pick of a track start prefilled from the play-by-play lineup. He verifies every track. No crossing frame of a run is proposed. Condition: a blind pilot of at least 30 track starts against his own picks at or above 0.90 (protocol.pre_label_policy); until it passes, track starts are shown without a guess. The box audit of this set: at least 0.95 of 188 audited boxes kept as they are; below that every key-frame box of the 25 clips is checked. Never shown: a track or a box from the tracker under test; an identity taken from a chain of the system under test; any face cue.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `clip_start_frame` | int (frame) |  |  |
| `clip_length_s` | number (s) |  | 30 s, or to the next camera cut if that comes first (at least 10 s) |
| `clip_kind` | class | half_court_set, transition, crowded_paint |  |
| `track` | id |  | a hand-verified track: one person from entry to exit of the clip, checked through every encounter |
| `box` | four numbers (pixel) |  | on key frames; between them interpolated on the verified track |
| `truth_kind` | enum | key_frame, interpolated_on_verified_track (pack list truth_kind) |  |
| `player` | roster slot |  | team and jersey number from the roster of that game, picked at the start of the track; names stay private |
| `team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `box_audit` | class | kept, redrawn | on the audited key-frame boxes |
| `landmarks` | list of named points |  | game-state clips only: six landmarks once a second, as in GS-VIS-09 |
| `run_player` | jersey number |  | runs: the player whose run is timed |
| `run_lines` | code | two of: baseline, free_throw_line_extended, three_point_top, division_line | runs: the two painted lines; their distance comes from config/court_ncaa_men.yaml, never from a click |
| `cross_a_frame` | int (frame) |  | runs: the first frame on which a foot is on or past the first line (the line_crossing anchor of the guide) |
| `cross_b_frame` | int (frame) |  | runs: the same for the second line |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |

**How the label is checked.** Agreement: box: share of audited boxes with intersection over union at or above 0.7 between the stored box and his (at least 0.95); identity: share of re-shown track starts and encounter checks with the same players (at least 1); time: share of re-marked crossing frames within 2 frames (at least 0.95). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-04 (one place per player), CC-09 (event order), CC-12 (live main camera only).

## Chapter 4. Named-spot checks on film (GS-TAC-12)

Order 4 of 33. Guide version draft-2. Tool: review tool. 172 work items, 1.24 h in all.

**What one label is.** Three checks of the named-spot dictionary against film. (1) On 86 shots: the court region of the shooter's last floor contact before the release and the side, as he sees it. The play-by-play coordinate of the same shot must land in the same region. (2) Twelve of those shots are corner threes, three for each team in each half: their side on film against the sign of the provider's x. (3) On the 86 drives of GS-TAC-04: every lift, drift, shake and fill by another attacker and the low man's rotation, each with the frame it starts, so that the timing windows of the dictionary can be compared with what players do. Capture radii and band edges are fitted to tracked positions, not to labels, and are not in this set.

**Rule and grammar references.** config/named_spots.yaml; docs/data/named_spots.md (section 12); requirement R-PC-23.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| shot spots | 86 | 12 | one shot opened from its play-by-play row: watch it once, two keys (region, side) |
| drives watched for responses | 86 | 40 | one drive, about 2.4 responses with two frames each |

**Rules.**

1. On a shot item key the court region of the shooter's last floor contact before the release and the side, as the offense sees it facing its basket. That is the rule of the three-point try (NCAA rule 5-1 Art. 5) and what the play-by-play records. The play-by-play coordinate is hidden.
2. A fading jumper that takes off with a toe on the arc and is behind the line in the air at the release. The region is the two-point region he took off from.
3. Key near boundary when his feet are within about 0.5 m of a region edge.
4. On a drive tag every lift, drift, shake and fill by another attacker, and the low man's rotation, each with the frame it starts and the frame he arrives.

**Edge cases.**

- A shooter with one foot on each side of an edge. The region of the foot nearer the basket, and near boundary set.
- A relocation that starts before the drive. Tag it; the timing may be negative.
- A player who only shifts his weight has not relocated. A relocation changes his spot.

**Examples, in words.**

- A three from the left corner as the offense sees it. Region corner three, side left, whatever side of the picture it is on.

**Skip.**

- capture radii, wing band edges, the dunker box: fitted to the density of tracked positions, not labelled
- zone and press anchors: fitted to tracked positions
- the grounded-foot classifier and the floor-position error: GS-VIS-09
- the shot-clock display convention: GS-STA-01
- NBA and Synergy coordinates: not held
- the hold game G04

**What the tool shows.** Shown to you: nobody. The session opens the shot item and hides the play-by-play coordinate; it opens each drive with the pick list of the four other attackers. Never shown: the play-by-play coordinate or its region beside the shot; a relocation word from the session.

**Not labelled yet.**

- Whether MSU staff use the spot words (slot, nail, dunker, short corner, lift, shake) the way the dictionary defines them. Staff are excluded for now. The words follow public coaching use; the check with staff stays open and no gold label depends on it.
- The transition thresholds of section 12 of the named-spots page (handler speed, set dwell). They are fitted on development breaks labelled by the chapter of GS-TAC-09, not on gold.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | code | shot_spot, drive_response |  |
| `shot_ref` | id |  | a shot item of GS-TAC-04 |
| `court_region` | enum | corner_three, wing_three, slot_three, top_three, long_mid_baseline, long_mid_wing, long_mid_top, short_mid, paint_non_ra, restricted_area, backcourt (`config/named_spots.yaml`, entries) | where the shooter last touched the floor before the release, by eye: the rule of the three-point try (NCAA rule 5-1 Art. 5) and rule_airborne_freeze of config/named_spots.yaml. A fading jumper that takes off with a toe on the arc is a two wherever he is at the release |
| `side` | code | left, middle, right | as the offense sees it, facing the basket it attacks |
| `near_boundary` | bool |  | he judges the feet within about 0.5 m of a region edge; such shots are counted apart |
| `coordinate_provider` | code | cbbd, espn | the two providers whose coordinates the repo holds |
| `drive_ref` | id |  | a drive item of GS-TAC-04; its start frame is the trigger |
| `response_player` | jersey number |  |  |
| `response_word` | enum | lift, drift, shake, fill (`config/movement_grammar/cuts.yaml`, items) | or low_man_rotation for the defense |
| `response_start_frame` | int (frame) |  |  |
| `response_end_frame` | int (frame) |  | the frame he arrives |

**How the label is checked.** Agreement: class: Cohen's kappa of the region and of the response word on re-shown items (at least 0.75); time: share of re-marked response frames within 2 frames (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-08 (named-spot membership), CC-09 (event order), CC-12 (live main camera only).

**For you to confirm.**

- The spot words follow public coaching use. Whether MSU staff use them the same way cannot be checked for now.

## Chapter 5. Turnovers (gold v0 into v1) (GS-TAC-01)

Order 5 of 33. Guide version draft-2. Tool: review tool. 131 work items, 1.40 h in all.

**What one label is.** One item is one turnover candidate: a play-by-play turnover row, a caption hit, or an event the session found and he accepted. The label says what kind it is (live ball with a steal, live ball without a steal, dead ball, not a turnover), who is charged, who gets the steal, and apart from that who touched the ball first (deflector), who ended with it (recoverer) and who committed an offensive foul. It follows the official statistics rule and the final ruling. Gold v0 holds 202 such items on 11 games. For v1 the 40 items the session resolved alone are confirmed by him, the 25 exhibition items are redone in full, 137 stay as they are, and every turnover of the three core games is added (about 66). That turnovers and steals happened and to whom they are credited is the official record; no label repeats it.

**Rule and grammar references.** NCAA statisticians' manual sections 4 (turnovers) and 6 (steals); config/movement_grammar/ball_actions.yaml (item ba_turnover_rules); config/vocab/violations_turnovers.yaml; requirement R-EV-30.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| label session-resolved items blind | 40 | 42.7 | one item of gold v0 that the session resolved alone, shown like a new item: the clip and the pick lists, no resolution. After he has keyed it, a difference from the session's resolution is shown once as "look again" |
| redo the exhibition items | 25 | 60 | one caption-only item, with questions to him (his rule 10) |
| census of the core games | 66 | 27.5 | one new item |

**Rules.**

1. Set the team with the ball first (GP-02). Then ask whether that team had control, or was entitled to the ball, before it lost it (GP-01).
2. A turnover is charged when a team that had control does not get a try off before the other team gains control, becomes entitled to the ball or scores. No control before the loss means not_a_turnover.
3. Where control was possible but not certain, the statistics rule assumes control. Key the kind by that rule and write "control in doubt" in the note.
4. live_steal means the other team takes the ball and play goes on, and a steal is credited. live_no_steal means play goes on and no steal is credited. dead_ball means a whistle ends the possession (violation, out of bounds, offensive foul). A steal is credited by default (owner decision of 25 Oct 2026, OD-3): live_no_steal is keyed only when it is clearly an errant pass straight to a defender who did not move to it, or a clearly unforced fumble, with no player of the gaining team near the loss (within about 2.5 m).
5. The steal credit follows the official rule (TO-S1 of the grammar). A strip: the taker. An interception: the interceptor, when he moved to the ball. A clean deflection that a teammate collects: the deflector. A slight tip, after which the ball keeps its flight and a second defender intercepts it: the second defender (the recoverer). In doubt between the two: the deflector. A ball knocked loose: the defender who knocked it. Deflector and recoverer are stored in every case (GP-03).
6. A muffed pass that could have been caught is charged to the receiver, not the passer (owner decision of 25 Oct 2026, OD-4). The passer is noted beside it.
7. A turnover by offensive foul is charged to the player who fouled, on or off the ball. He is stored again in offensive_foul_by (GP-04).
8. Live and dead ball are our words. The statistics manual has one turnover statistic and one steal statistic.

**Edge cases.**

- The period or game clock runs out before a try can be released. No turnover is charged (TO-E1).
- The shot clock runs out. That is a violation: a dead-ball turnover charged to the team, no steal.
- A throw-in pass is intercepted. Turnover on the thrower, steal to the interceptor, kind live_steal.
- A held ball after the offense had player control. With the arrow to the defense, turnover on the player tied up and steal to the defender who got a hand on the ball. With the arrow to the offense, not_a_turnover.
- A held ball on a rebound nobody controlled. Not a turnover.
- Play is stopped (injury, a wet floor) after the defense has secured the ball. The turnover and the steal stand.
- The clip shows a review and the call is reversed. Label the final ruling (GP-06). If the final ruling leaves no loss of the ball, not_a_turnover.
- Two items show the same loss of the ball. One is kept and the other is merged_duplicate (GP-07).

**Examples, in words.**

- A pass to the wing is knocked off its line by one defender (a clean deflection) and picked up by a second defender who did nothing but collect it. Kind live_steal, steal credit to the deflector, deflector the first defender, recoverer the second.
- A pass to the wing is barely touched by one defender, keeps its flight, and a second defender steps in and intercepts it. Kind live_steal, steal credit to the second defender (the slight-tip case), deflector the first defender, recoverer the second.
- A lob thrown to nobody lands with a defender who takes one step to it. A steal is credited by default (OD-3): live_steal, credit to him. Only a ball that hits a defender who stood still, with no teammate of his near, is live_no_steal.
- A rebounder lands with the ball in both hands and it is ripped out. He had control, so live_steal. A rebounder gets only his fingertips on the ball and an opponent takes it. No control, so not_a_turnover.
- A screener moves into a defender while his teammate dribbles. Dead_ball, charged to the screener, offensive_foul_by the screener, no steal.
- The clip opens on the scorer's table and a slow-motion angle. Returned as misaligned (kind replay_not_event). The live event before it is its own item.

**Skip.**

- replay and review-centre footage: a clip that shows only a replay is returned as misaligned (his rule 5)
- the hold game G04
- the 535 items of the session's first pass on 23 more games: never gold, they order the queue only
- items marked unsure stay in the list and are read by no test

**What the tool shows.** Shown to you: nobody yet. Every item is shown blind: the play-by-play gives the type and the two teams' lineups as pick lists, and no kind is proposed. The session rates every item blind beside him; when 30 items it rated 85 or more have been keyed by him and at least 27 of them agree, the kind may be proposed at 85 or more, never "not a turnover" (core protocol.pre_label_policy). Condition: every flagged item is shown, with or without a proposal: the four misses were the items a proposal would have hidden. Never shown: not a turnover: the session missed all four, so it never proposes it and never drops an item; charged player, steal credit, deflector, recoverer, offensive foul: no pilot measured them; any kind at confidence below 85; the session's resolution of a gold v0 item before he has keyed it: 30 of the 40 session-resolved items outside the exhibition were resolved at confidence 75 to 82, the band in which the pilot was right on 6 of 9.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_id` | id |  | v0 items keep their v0 id; census items get a new one |
| `period` | int |  |  |
| `clock_s` | float (s) |  | game clock of the play-by-play row; the clock map places the clip |
| `video_s` | float (s) |  | second of the event in the clip; changed by him only when the clip is misaligned |
| `source` | code | pbp_row, caption, session_found |  |
| `pbp_type` | enum | 21 values (`config/vocab/violations_turnovers.yaml`, turnover_types) | from the play-by-play row; empty for caption items |
| `offense_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) | decided first, before anything else (his rule 2) |
| `kind` | code | live_steal, live_no_steal, dead_ball, not_a_turnover, merged_duplicate, replay_not_event, unsure | the seven kinds of gold v0. No list of them exists in the repo (asked of core.enums: turnover_kind) |
| `charged_player` | jersey number |  | the player charged, or team; on the roster and on the court (CC-03) |
| `steal_credit` | jersey number |  | or none; by the official steal rule, not by who touched first |
| `deflector` | jersey number |  | first touch by the gaining team, or none (his rule 3) |
| `recoverer` | jersey number |  | the player who ends with the ball, or none |
| `offensive_foul_by` | jersey number |  | who fouled, apart from who is charged the turnover (his rule 4) |
| `rule` | code | TO-C1, TO-C2, TO-D1, TO-E1, TO-S1 and the other ids of ba_turnover_rules | only on items where his label and the play-by-play differ: the rule that decided it (config/movement_grammar/ball_actions.yaml item ba_turnover_rules) |
| `note` | text |  |  |
| `decided_by` | code | first_pass_agrees, accepted_proposal, second_pass, session_resolution (v0 history); owner for every v1 item |  |

**How the label is checked.** Agreement: class: Cohen's kappa of the kind on re-shown items, with raw agreement and the confusion table; owner against the session beside it (at least 0.75); identity: share of re-shown items with the same charged player and the same steal credit (at least 1). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- The seven kinds of gold v0 are kept as they are. Confirm the wording of live_no_steal, which you did not use in the first pass.
- The steal rule above (tipper by default) is the NCAA reading. Other rule books always credit the first deflector. Confirm that the NCAA reading is the one gold follows.

## Chapter 6. Jersey numbers and the readable share (GS-VIS-05)

Order 6 of 33. Guide version draft-2. Tool: cvat. 755 work items, 6.29 h in all.

**What one label is.** One player followed by eye through one 6 s window of main-camera play. The label is his true number, the stretches of the window in which a person can read that number on the single frame (each marked full or partial, front or back), and his height in pixels. No system is needed to get the first answer: the share of frames with a readable number, the readable stretches per visible second and the share of 6 s windows with none come from the labels alone. They are the first of the three identity inputs that must be measured before any tuning, and they decide whether the dense identity set is worth its cost on the recordings we have.

**Rule and grammar references.** config/identity_pack.yaml (open question OQ-3, cue jersey number); docs/research/identity_unique_lock.md; requirements R-ID-04 and R-ID-05.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| windows | 755 | 30 | one followed player per window |

**Rules.**

1. Follow the one player the tool marks through the 6 s window. First say who he is, by team and number from the pick list.
2. Then play the window at half speed and hold the key down for as long as every digit can be read on the single frame in front of you, without using what you already know.
3. Key each held stretch as full (every digit) or partial (at least one digit, not all), and as front or back.
4. Click the top of his head and his ground point once, on the first still, for his height in the picture.

**Edge cases.**

- You know who he is from his shoes or his place on the floor, but no frame shows the number. The stretches stay empty and the true number is still stored.
- A two-digit number with one digit behind an arm. Partial.
- You cannot say who the player is even after scrubbing the whole window. Key cannot identify; the window is counted and not labelled.
- The window cuts to a close-up. The close-up frames do not count as readable.

**Examples, in words.**

- A guard brings the ball up with his back to the camera for two seconds, then turns. One stretch full and back for the two seconds, then nothing.
- A centre stands side-on in the lane for the whole window. No stretch. That window is one of the windows with no read, which the test needs to know about.

**Skip.**

- close-ups and replays: a number read there is not a read on a tracked chain
- windows in which he cannot say who the player is even after scrubbing: counted per stratum, not labelled
- the hold game G04

**What the tool shows.** Shown to you: session: cuts the windows and offers the ten numbers on the court from the play-by-play lineup as a pick list. Condition: no value is pre-filled. A number guess may be shown only after this set has measured the readable share and a blind pilot of at least 30 windows reaches 0.90 (protocol.pre_label_policy). Never shown: a number from the reader under test; any face cue.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `window_start_frame` | int (frame) |  | the anchor still; the window runs 6 s forward |
| `anchor_rank` | int |  | the sampler's draw: the k-th on-court player from the left of the anchor still |
| `player` | roster slot |  | team and number from the roster of that game; names stay private; no face crop is stored (OD-GL-5) |
| `true_number` | text |  | as on the roster, one or two digits |
| `legible_runs` | list of frame intervals |  | held key while every digit can be read on the single frame, at half speed |
| `run_legibility` | class | full, partial | partial: at least one digit can be read, not all |
| `run_side` | class | front, back, both, none |  |
| `player_height_px` | number (pixel) |  | two clicks at the anchor still: top of the head, ground point |
| `kit_font` | text |  | team, season and kit: the font registry key of R-DT-18 |
| `resolution` | class | 720p30, 1080p29_97 |  |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |

**How the label is checked.** Agreement: reading: share of re-shown windows with the same number (at least 0.995); class: Cohen's kappa of "the window has a readable stretch" between the two passes; the difference in readable frames is printed (at least 0.8). Checks that send an item back: CC-03 (numbers on the roster), CC-12 (live main camera only).

**For you to confirm.**

- Readable means you could read it cold on that one frame. Confirm this strict reading; a looser one would overstate what a reader can do.

## Chapter 7. Substitution times and lineups from video (GS-STA-08)

Order 7 of 33. Guide version draft-2. Tool: review tool. 259 work items, 2.03 h in all.

**What one label is.** One label is one substitution window: a dead ball in which the play-by-play logs at least one substitution. He marks the frame on which the first new player steps onto the court, reads the numbers of who came in and who went off, and keys whether the play-by-play rows are right. If the change is not shown (a replay or a cut break covers it), he reads the numbers of the new players at the first live picture after it. At the start of each half he confirms all ten players once. From then on the lineup of every possession is known by video, and the gap between the play-by-play time and the step-on frame is the lag the identity pack waits for.

**The truth of this label.** Who is on the court, by jersey number on the picture. The play-by-play is the claim that is checked.

**Rule and grammar references.** docs/research/identity_unique_lock.md (substitution timing); config/identity_pack.yaml; requirement R-SY-16.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| windows shown | 196 | 32 | watch the dead ball at double speed (15 s), mark the step-on (5 s), read the numbers in and off (10 s), one key |
| windows not shown | 49 | 14 | jump to the first live picture, read the new numbers |
| period starts | 14 | 25 | read ten numbers |

**Rules.**

1. One item is one dead ball in which the play-by-play logs a substitution. Mark the frame on which the first new player crosses the boundary line.
2. Read the numbers of the players who come in and of those who go off from the picture. The play-by-play rows are shown as the claim; key whether they are right.
3. If the change is not shown, jump to the first live picture after it and read the numbers of the new players there.
4. At the start of each half confirm all ten players once.

**Edge cases.**

- A player waits at the scorer's table and enters two dead balls later than the row says. The step-on frame is the frame he really enters; key the row as wrong_dead_ball.
- Two players enter together. The step-on frame is the first of them.
- A number cannot be read during the whole stint. Key the player unread; the stint leaves the lineup test.
- The recording cut the break out. Key not_shown; the item gives no lag.

**Examples, in words.**

- A whistle for a foul, two players jog on from the table while the free-throw shooter walks to the line. Step-on at the first foot over the sideline, two numbers in, two numbers off, row check right.

**Skip.**

- changes made during a break that the recording cut out: the window keeps visibility not_shown and gives no lag
- a number that cannot be read at all in the stint: the player is marked unread and the stint leaves the lineup test
- the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play rows of the window (who in, who off, the clock second) are shown as the claim to check. Condition: no frame is proposed and no row is accepted without a number read. The session proposes nothing of its own. Never shown: the play-by-play time as the time of the change; a lineup from the tracker under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `window_ref` | int |  | the dead ball, by period and clock second; private |
| `period` | int | 0 to 9 |  |
| `stoppage` | enum | challenge, foul, held_ball, injury, intermission, none, period_end, review, timeout_media, timeout_team, violation (`config/state_machine.yaml`, dimensions.stoppage.values) | from the play-by-play |
| `visibility` | class | seen_on_main_camera, seen_on_other_shot, not_shown |  |
| `step_on_frame` | int (frame) |  | first new player crosses the boundary line; good to 0.5 s |
| `players_in` | list of int |  | jersey numbers with team |
| `players_off` | list of int |  |  |
| `row_check` | class | row_right, wrong_player, missing_row, extra_row, wrong_dead_ball |  |
| `first_seen_frame` | int (frame) |  | not-shown windows: first live frame on which a new player's number is read |
| `lineup_home` | list of int |  | period starts only: five numbers |
| `lineup_away` | list of int |  |  |

**How the label is checked.** Agreement: identity: share of re-shown windows with the same players in and off (at least 1); time: share of re-shown step-on marks within 0.5 s (15 frames): the lag is read in seconds, so the 2-frame rule of the pack does not fit (at least 0.95). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-04 (one place per player), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- Step-on is the boundary line, not the moment he takes his defensive position. Confirm.

## Chapter 8. Orientation slices and torso facing (GS-VIS-02)

Order 8 of 33. Guide version draft-2. Tool: cvat. 3,757 work items, 4.36 h in all.

**What one label is.** One on-court player on one still, with his box and three things about his body: the orientation slice (one of the seven of R-ID-02), where his chest points (an arrow on the floor plane), and his stance. The slice part is a balanced sample, 405 player-frames per slice, because every slice needs its own verdict. Common slices come from the boxes of GS-VIS-01. Rare slices (bent over, airborne, on the floor) are topped up from play-by-play windows where they happen.

**Rule and grammar references.** requirements R-ID-02 (the seven slices) and R-DT-10.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| slice keys on gold frames | 1,101 | 2 | stage 1: three random boxes per boxed gold frame, frames 1-367 |
| slice keys on gold frames, stage 2 | 1,104 | 2 | three random boxes per gold frame on frames 368-735, once stage 2 of GS-VIS-01 has boxed them |
| top-up stills found | 331 | 10 | stepping inside an event window to a still that shows the slice, two players per still |
| top-up boxes | 661 | 7 | 251 bent over, 350 airborne and the about 60 on the floor that three games are expected to show |
| facing arrows with stance keys | 560 | 6 | one dragged arrow, one stance key, one hands-up key |

**Rules.**

1. Key the slice of the marked player by what the camera sees of his torso. Facing the camera, back turned, side left, side right, bent over, airborne, on the floor.
2. Bent over, airborne and on the floor win over the four facing slices when they apply.
3. For the facing part drag the arrow on the floor in the direction his chest points, then key the stance and whether a hand is up.

**Edge cases.**

- Between two facing slices (three-quarter view). Take the slice that shows more of the chest or the back; the arrow carries the exact direction.
- Less than half of the body is in the picture. Skip the player.
- Airborne or on the floor. No facing arrow.
- A crouch in a defensive stance is not bent over. Bent over means the torso is near level, as on a loose ball or a box-out.

**Examples, in words.**

- A defender slides with his back to the camera and knees bent. Slice back turned, stance defensive crouch, arrow away from the camera.
- A player dives on a loose ball. Slice on the floor, no arrow.

**Skip.**

- replay, slow-motion and non-main-camera stills
- players with less than half of the body in the frame
- the facing arrow of airborne and on-the-floor players: no floor direction can be read
- the hold game G04

**What the tool shows.** Shown to you: session: proposes the top-up windows from the play-by-play. The slice is proposed only after the pilot. Condition: a blind pilot of at least 30 player-frames per slice guess at or above 0.90 (protocol.pre_label_policy); until then every slice is keyed without a guess. The facing arrow is never pre-filled. Never shown: a facing angle from the pose model under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  |  |
| `box` | four numbers (pixel) |  | the box of GS-VIS-01, or a new box on a top-up still |
| `orientation` | enum | facing_camera, back_turned, side_left, side_right, bent_over, airborne, on_the_floor (pack list orientation_slice) |  |
| `torso_facing_deg` | number (degrees) |  | direction of the chest on the floor plane, from an arrow he drags at the feet; converted with the frame's court mapping. Not asked for airborne and on_the_floor |
| `stance` | class | upright, defensive_crouch, post_seal, box_out, running, shooting, on_the_floor |  |
| `hands_up` | bool |  |  |
| `airborne` | bool |  | both feet off the floor |
| `source` | class | gold_frame, event_window_top_up |  |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |

**How the label is checked.** Agreement: class: Cohen's kappa of the orientation slice between the first key and the blind re-show, with the confusion table (at least 0.8); class: Cohen's kappa of the facing sector (eight sectors of 45 degrees) between the two arrows; the median difference in degrees is printed beside it (at least 0.8). Checks that send an item back: CC-01 (five per team), CC-12 (live main camera only).

**For you to confirm.**

- The seven stance words of the list (upright, defensive crouch, post seal, box out, running, shooting, on the floor).

## Chapter 9. Team labels by jersey pairing (GS-VIS-03)

Order 9 of 33. Guide version draft-2. Tool: cvat. 488 work items, 1.18 h in all.

**What one label is.** The team of every box. For the players this is no new mark: a box of GS-VIS-01 was drawn for the team the sampler named, so it carries home or away. New here are the referees, boxed on the first 158 gold frames, and one label per recording of the pool: the kit colours of both teams, which is the jersey pairing nobody has written down.

**Rule and grammar references.** requirements R-DT-03 and R-ID-08.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| referee boxes | 472 | 7 | four extreme clicks per box |
| kit colours per recording | 16 | 60 | one look at the opening minutes of each coded gold game other than the hold game |

**Rules.**

1. A player box carries the team the tool named when it was drawn. Nothing is keyed again.
2. Box each referee in the picture on the stills the tool opens for it.
3. Once per recording, look at the opening minutes and key the kit of each team as main colour, trim colour and number colour.

**Edge cases.**

- A referee is half hidden. Box what can be seen.
- A team wears an alternate kit. Key what is worn in this game, not the usual colours.
- Both teams are light or both are dark. Key the true colours; the pairing is what the test needs to know.

**Examples, in words.**

- A home team in white with green trim and green numbers, a visitor in dark blue with gold trim and white numbers. Two kit labels; the jersey pairing follows.

**Skip.**

- coaches, bench and crowd: no box. Which non-players leak through the filter is an error audit after each model run, not a label
- replay, slow-motion and non-main-camera stills
- the hold game G04

**What the tool shows.** Shown to you: session: the team of a player box is set by the sampler's named team, not guessed. Referee boxes are proposed only after the box pilot of GS-VIS-01. Condition: the box pilot of GS-VIS-01 (at least 30 frames, 0.90 at intersection over union 0.7); until then he draws the referee boxes. Never shown: a team guessed from colour by a model.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  |  |
| `box` | four numbers (pixel) |  |  |
| `person_class` | class | on_court_player, referee |  |
| `team` | enum | home, away, none (`config/state_machine.yaml`, dimensions.team_control.values) | none for a referee |
| `kit_home` | text |  | per recording: main colour, trim colour, number colour |
| `kit_away` | text |  | per recording |
| `jersey_pairing` | text |  | derived: the ordered pair of main colours |

**How the label is checked.** Agreement: class: Cohen's kappa of the class (home, away, referee) on re-shown boxes (at least 0.8); box: share of re-shown referee boxes at intersection over union 0.7 (at least 0.95). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-04 (one place per player).

## Chapter 10. Identity player-frames (GS-VIS-04)

Order 10 of 33. Guide version draft-2. Tool: cvat. 6,662 work items, 7.89 h in all.

**What one label is.** Who each on-court player is, on hand-verified tracks. Two parts with two jobs. The DENSE part is the identity pack's gold sample: stretches of live play in which every player has a hand-verified track, with truth on every frame near cuts, chain boundaries and encounters and at 2 Hz elsewhere. It is the exposure in which a swap can be seen, so it carries the zero. The SLICE part is the 2,000 player-frames of the gold-v1 definition, re-sized: a balanced sample over the seven body orientations, drawn from inside the dense part, which adds one label (the orientation) and carries the coverage figure per slice.

**Rule and grammar references.** config/identity_pack.yaml (gold_sample, acceptance ACC-1); docs/data/identity_pack.md; requirement R-ID-01.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| stretch starts | 3,000 | 4 | the ten players at the start of each main-camera stretch: 6 games x 50 stretches x 10 |
| encounter checks | 1,800 | 6 | one look per encounter that the two tracks did not trade places: 6 games x 25 min x 12 per live minute |
| orientation slices | 1,862 | 3 | confirm the slice of each sampled player-frame |

**Rules.**

1. At the start of each main-camera stretch name the ten players, each by team and number from the pick list (GP-12).
2. At each encounter the tool shows, look once and say whether the two tracks came out with the players they went in with.
3. A track is one person from the frame he enters to the frame he leaves. If a track changes person, cut it; never rename it part-way.
4. For the slice part confirm the orientation slice of the marked player-frame.

**Edge cases.**

- Two teammates of like build cross and no number shows for some seconds. If you cannot say who is who from the film, mark the encounter unsure. An unsure encounter ends both tracks as truth.
- A player leaves the picture and comes back. That is a new track with the same player.
- A substitution inside the stretch. The new player starts a new track from the frame he steps on.
- A referee or a coach walks through. They carry no identity; their class comes from the box set.

**Examples, in words.**

- A ball screen at the top with a switch. Screener and user and both defenders pass through one encounter group; one look confirms that four tracks came out right.

**Skip.**

- replay, slow-motion and non-main-camera frames (GS-VIS-11 gives the segments)
- players out of view: they are listed as missing, not labelled
- referees, bench and staff: person class of GS-VIS-01
- dead-ball time outside the five substitution windows of a game

**What the tool shows.** Shown to you: session: boxes and tracks proposed from key frames it has stepped through; the roster pick of a stretch start prefilled from the stretch before and the play-by-play lineup. Condition: a blind pilot of at least 30 stretch starts against his own picks at or above 0.90 (protocol.pre_label_policy); until it passes, stretch starts are shown without a guess. Never shown: an identity taken from a chain of the system under test; any face cue or headshot; a jersey number guess shown before GS-VIS-05 has measured the read rate.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  | frame index of the file; video time is stored beside it |
| `track` | id |  | a hand-verified track: one person from entry to exit, checked through every encounter |
| `player` | roster slot |  | team and jersey number from the roster of that game. Names stay in the private roster. No face crop and no headshot is stored or shown (OD-GL-5) |
| `team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `in_view` | bool |  |  |
| `truth_kind` | enum | key_frame, interpolated_on_verified_track (pack list truth_kind) |  |
| `context` | enum | open_floor, encounter, crossing, camera_cut_window, chain_boundary, substitution_window, frame_entry (pack list identity_context) |  |
| `orientation` | enum | facing_camera, back_turned, side_left, side_right, bent_over, airborne, on_the_floor (pack list orientation_slice) | slice part only |
| `camera_shot_type` | enum | main_wide (`config/state_machine.yaml`, dimensions.camera_shot_type.values) | only main-camera frames carry identity truth |

**How the label is checked.** Agreement: identity: share of re-shown stretch starts and encounter checks with the same player (at least 1). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-04 (one place per player), CC-09 (event order), CC-12 (live main camera only).

**For you to confirm.**

- Whether this set is labelled at all on the recordings we have (open question OQ-GL-1). The jersey-number and substitution chapters come first and decide it.

## Chapter 11. Ball on sampled frames (GS-VIS-07)

Order 11 of 33. Guide version draft-2. Tool: review tool. 392 work items, 1.31 h in all.

**What one label is.** The ball on one still: whether it can be seen, where its centre is, who holds it and what state it is in. The stills are the first 392 gold frames, so each one already has its players marked. He looks at a strip of 2 s around the still, because a state (passed, loose) cannot be read from one frame.

**Rule and grammar references.** requirements R-BL-01, R-BL-02 and R-BL-03; config/state_machine.yaml (dimension ball_status).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| ball stills | 392 | 12 | visibility, centre, state and holder on one still |

**Rules.**

1. Watch the 2 s strip round the still, then label the still.
2. Key whether the ball is visible, hidden by a player or out of the frame. If visible, click its centre.
3. Key the state on that frame (held, dribbled, passed, shot, loose, out of bounds, dead) and click the holder if a player controls it.

**Edge cases.**

- The ball is a blur. Click the middle of the blur and keep it visible.
- The ball is between the hand and the floor on a dribble. State dribbled, holder the dribbler.
- A pass is in the air. State passed and no holder.
- Two players have hands on the ball. State loose until one controls it (GP-01).
- A second ball lies at the edge of the picture (a ball boy). Only the game ball is labelled.

**Examples, in words.**

- A post player holds the ball over his head with a defender at his back. Visible, centre clicked, held, holder clicked.
- A shot is at the top of its arc above the picture. Out of the frame, state shot, no holder.

**Skip.**

- replay, slow-motion and non-main-camera stills
- timeouts and intermissions
- the hold game G04

**What the tool shows.** Shown to you: session: none until the pilot; the still and its 2 s strip are prepared. Condition: a blind pilot of at least 30 stills with the state right on 0.90 (protocol.pre_label_policy); the ball centre is never pre-filled. Never shown: a ball position from the detector under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  |  |
| `ball_visibility` | class | visible, hidden_by_player, out_of_frame |  |
| `ball_centre` | two numbers (pixel) |  | one click; only when visible |
| `ball_state` | class | held, dribbled, passed, shot, loose, out_of_bounds, dead | R-BL-03 names the seven states |
| `ball_status` | enum | live, dead (`config/state_machine.yaml`, dimensions.ball_status.values) |  |
| `holder_point` | two numbers (pixel) |  | a click on the holder's body; empty when nobody controls the ball |
| `holder_team` | enum | home, away, none (`config/state_machine.yaml`, dimensions.team_control.values) |  |

**How the label is checked.** Agreement: class: Cohen's kappa of the ball state between the first label and the blind re-show (at least 0.8); point: median distance between the two ball clicks, in metres at the ball (at most 0.1). Checks that send an item back: CC-02 (one ball), CC-07 (legal transitions), CC-12 (live main camera only).

## Chapter 12. Ball event times, touches and rim contact (GS-VIS-08)

Order 12 of 33. Guide version draft-2. Tool: review tool. 748 work items, 5.11 h in all.

**What one label is.** Two kinds of item, each marked by stepping frames. A touch item is one player's touch of the ball: the frame the pass to him leaves the passer, the frame he catches it, how many times he dribbles, with which hand, and the frame the ball leaves him again (pass, shot or turnover). A shot item is one field-goal try: the release frame and, for a miss, what the ball hit. One touch item gives a pass start, a catch, a touch time and a dribble count at once. On 86 of the shot items that are jump shots four more frames are marked, the key moments the movement fingerprint reads: the dip, the set point, the take-off and the landing. On 30 of those the twelve joints of the shooter are clicked at the release, so that the error of the pose model can be stated.

**Rule and grammar references.** requirements R-BL-04, R-BL-06 and R-EV-04; decision K07.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| touch items | 294 | 37 | watch 6 s; three frame marks at 8 s; dribble count 4 s; hand, kind and player 3 s |
| next catches | 44 | 8 | one more frame mark |
| shot items | 294 | 13 | watch 4 s; release mark 8 s; contact key on misses |
| jump-shot key moments | 86 | 32 | on a jump shot that is already open: step to the dip, the set point, the take-off and the landing |
| body points at the release | 30 | 20 | twelve joints clicked on the release frame, or keyed not visible |

**Rules.**

1. A touch item is one player's touch. Mark the frame the pass to him leaves the passer, the frame he controls it, and the frame it leaves him. Count the bounces and key the hand.
2. A shot item is one field-goal try. Mark the release frame. For a miss key what the ball hit.
3. Every mark uses the anchor table. The release is the last frame a hand is on the ball; the catch is the first frame of control.

**Edge cases.**

- A bobbled catch. The catch frame is the frame control begins, not the first touch.
- A touch that starts with a rebound, a steal or a hand-off has no pass start. Leave it empty and key the start kind (hand_off for a ball given hand to hand).
- A catch-and-shoot in one motion. Catch and release are still two frames.
- A tip that nobody controls is not a touch. It belongs to the loose-ball part of the hustle chapter.
- Hands hidden by a body at the release. Mark the first frame the ball is clearly free and key hidden.

**Examples, in words.**

- A guard catches on the wing, takes two dribbles with his right hand and passes to the corner. Pass start, catch, two dribbles, right, release, kind pass.
- A jump shot hits the back of the ring and bounces out. Release frame, rim contact back rim.

**Skip.**

- free throws: no pass, no dribble, a fixed release spot
- events seen only in a replay
- tips and deflections that nobody controls: they are loose-ball events of GS-TAC-05
- jumps that are not shots (rebounds, blocks): not marked
- any point of the head or the face
- the hold game G04

**What the tool shows.** Shown to you: session: cuts the clip from the play-by-play row and the clock map (a machine reading); no frame is proposed. Condition: no frame is pre-filled. Frame proposals open only after a blind pilot of at least 30 events with 0.90 within 1 frame of his. Never shown: an event time from the tracker under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | class | touch, shot |  |
| `touch_start` | class | pass, hand_off, rebound, steal, throw_in | hand_off: the ball is given hand to hand; such a touch has no pass start |
| `pass_start_frame` | int (frame) |  | the release anchor of the guide: the first frame on which the ball is separated from the passer's hands; empty when the touch does not begin with a pass |
| `catch_frame` | int (frame) |  | first frame the receiver controls the ball |
| `dribble_count` | int |  | bounces between catch and release |
| `hand` | class | left, right, both, unknown |  |
| `release_frame` | int (frame) |  | the first frame on which the ball is separated from the hands (t_rel of config/named_spots.yaml); one anchor for shots, passes, free throws and throw-ins. For a hand-off: the first frame on which only the receiver holds the ball |
| `release_kind` | class | pass, hand_off, shot, turnover, whistle |  |
| `dip_frame` | int (frame) |  | key moments: the frame on which the ball is lowest between the catch (or the last dribble) and the release |
| `set_point_frame` | int (frame) |  | key moments: the last frame before the ball starts forward and up toward the basket (the top of the lift) |
| `take_off_frame` | int (frame) |  | key moments: the first frame on which neither foot touches the floor; empty for a set shot |
| `landing_frame` | int (frame) |  | key moments: the first frame on which a foot touches the floor again |
| `body_points` | list of named points (pixel) |  | on 30 jump shots, at the release frame: the twelve joints of core.enums.body_point, each a click or not visible. No point of the head or the face (OD-GL-5) |
| `next_catch_frame` | int (frame) |  | the catch of the outgoing pass, on 44 touch items only |
| `rim_contact` | class | front_rim, back_rim, side_rim, backboard_only, airball, blocked | missed shots only |
| `try_state` | enum | in_flight, ring_contact (`config/state_machine.yaml`, dimensions.try_in_flight.values) | derived from the release frame and the rim contact |
| `player_point` | two numbers (pixel) |  | a click on the player at the catch or release frame |
| `fps` | number (frames per second) |  | 30.0 on the core files; stored per file (K07) |

**How the label is checked.** Agreement: time: share of re-shown marks within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); count: share of re-shown touches with the same dribble count (at least 0.95); class: Cohen's kappa of the rim contact class (at least 0.8). Checks that send an item back: CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

## Chapter 13. Game clock and scorebug (GS-STA-01)

Order 13 of 33. Guide version draft-2. Tool: review tool. 3,534 work items, 7.44 h in all.

**What one label is.** The clock the scorebug shows, to the frame. R-SR-01 asks the clock state on every frame, right within 0.1 s on 99.5 % of them. One game has about 132,000 frames in period, and above 1:00 the bug shows whole seconds, so truth cannot be a label per frame. Truth is a sample of INSTANTS: one video frame, the reading on it, and the two tick frames (the frames on which the digit changes) that bracket it. Between two ticks the clock is known to one frame. The same items carry the shot clock, the running flag and the period. Three smaller parts add the clock starts with their trigger, the shot-clock resets with their cause, and instants inside hidden stretches whose clock is pinned by the readings on both sides.

**The truth of this label.** The clock as the bug displays it, aligned to its ticks. How far the bug lags the official clock is not in this set: it is R-SY-14 (GS-STA-02).

**Rule and grammar references.** config/state_machine.yaml (dimensions game_clock_running, shot_clock_status, ball_status); config/vocab/shot_clock_resets.yaml; requirements R-SR-01 and R-SR-17; docs/data/live_game_state.md.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| visible instants | 2,416 | 8 | confirm the reading and the two tick frames on a zoomed strip |
| clock starts | 188 | 10 | a 3 s clip: mark the touch frame, pick the trigger |
| shot-clock resets | 507 | 6 | confirm the values before and after and the cause proposed from the play-by-play |
| hidden instants | 423 | 6 | confirm that the readings on both sides pin the clock |

**Rules.**

1. Confirm the reading as the scorebug shows it. Do not correct it to what the clock should say.
2. Confirm the two tick frames, the frame on which the shown value appeared and the frame on which it changes. If the clock is stopped there is no next tick and the field stays empty.
3. For a clock start mark the frame of the touch that starts the clock and pick the trigger (throw-in touch, jump-ball tap, free-throw touch, period start).
4. For a shot-clock reset confirm the value before, the value after (30, 20 or no reset) and the cause from the list.
5. For a hidden instant confirm only that the readings on both sides pin the clock. If the clock may have stopped inside the gap, reject the item.

**Edge cases.**

- Under one minute the bug shows tenths. The tick frames are then the tenth before and the tenth after.
- The bug fades in or out on the frame. If any digit is not fully drawn, key the bug as not visible for that frame.
- A replay carries its own bug. That is not the live clock; reject the item (GP-05).
- The shot-clock slot is dark. The shot-clock field stays empty and the status is keyed from the state list, not guessed from the game clock.
- The reading the tool proposes is wrong by one digit. Type the right one; the item is stored as corrected.

**Examples, in words.**

- The bug shows 12:34 and changes to 12:33 nine frames later. Reading 12:34, previous tick the frame on which 12:34 appeared, next tick the frame nine frames on.
- A throw-in after a made basket. The clock starts on the frame the ball is touched inbounds, not on the frame the pass is released.

**Skip.**

- frames outside a period (pregame, intermission, final)
- replay, slow-motion, commercial and studio frames (GS-VIS-11): a bug inside a replay is not the live clock
- hidden stretches longer than 10 s and those in which the clock stopped part of the way: their truth cannot be pinned from the bug
- the two tournament replays until OQ-GL-4 is answered

**What the tool shows.** Shown to you: machine reading: the 1 fps clock map gives the shown value; the session finds the two tick frames by stepping the bug crop frame by frame. Never shown: a value reckoned by the system under test as truth for a visible frame; a play-by-play clock as truth for a time (it is to the second and late).

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `frame` | int (frame) |  |  |
| `bug_visible` | bool |  | state-machine dimension scorebug_visible |
| `period` | int | 0 to 9 |  |
| `game_clock_display` | text |  | as shown: m:ss above one minute, ss.t below |
| `prev_tick_frame` | int (frame) |  | the frame on which the shown value appeared; +-1 frame |
| `next_tick_frame` | int (frame) |  | the frame on which it changes; empty when the clock is stopped |
| `game_clock_s` | float (s) |  | derived: the shown value minus the frames since prev_tick_frame over the frame rate; not typed by hand |
| `game_clock_running` | enum | running, stopped (`config/state_machine.yaml`, dimensions.game_clock_running.values) |  |
| `shot_clock_display` | text |  | as shown, or empty when the slot is dark |
| `shot_clock_status` | enum | running, stopped, off (`config/state_machine.yaml`, dimensions.shot_clock_status.values) |  |
| `ball_status` | enum | live, dead (`config/state_machine.yaml`, dimensions.ball_status.values) |  |
| `situation` | enum | running_whole_seconds, stopped, start_stop_window, last_minute_tenths, after_bug_return, hidden_pinned (pack list clock_situation) |  |
| `start_trigger` | enum | throw_in_touch, jump_ball_tap, free_throw_touch, period_start (pack list clock_start_trigger) | clock-start part only |
| `start_frame` | int (frame) |  | clock-start part: the frame of the touch that starts the clock |
| `first_change_frame` | int (frame) |  | clock-start part: the first frame on which the shot clock shows a new digit |
| `reset_value_before` | int (s) |  | reset part |
| `reset_value_after` | int (s) |  | reset part: 30 or 20, or no reset |
| `reset_cause` | enum | 41 values (`config/vocab/shot_clock_resets.yaml`, causes) | reset part: one of the 41 causes of the rules vocabulary |
| `hidden_age_s` | float (s) |  | hidden part: seconds since the last reading |

**How the label is checked.** Agreement: reading: share of re-shown instants with the same reading (at least 0.995); time: share of re-shown tick frames and start frames within 2 frames (at least 0.95); class: Cohen's kappa of the start trigger and of the reset cause (at least 0.8). Checks that send an item back: CC-05 (clock monotone), CC-06 (ticks one second apart), CC-07 (legal transitions), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- Whether the first 100 instants take you 4 s or less each. That decides the size of this set (open question OQ-GL-11).

## Chapter 14. Make frames (GS-STA-03)

Order 14 of 33. Guide version draft-2. Tool: review tool. 273 work items, 0.95 h in all.

**What one label is.** One label is the make frame of one made basket: the first frame on which the centre of the ball is below the ring plane, found by stepping frames on a zoomed view of the rim, good to 1 frame. With it he keys what could be seen: the ball through the net, the net moving, both or neither, and whether the make was shown live on the main camera. That a basket was made, by whom and for how many points is the play-by-play; nobody labels it. Every made field goal of the four timing games is marked, and a sample of made free throws.

**The truth of this label.** The frame, not the fact. The fact of a make and its points are the official record.

**Rule and grammar references.** decision K07; requirements R-MB-01 and R-MB-04; config/live_state/core.yaml (acceptance ACC-LS-G2).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| field-goal makes | 208 | 14 | watch 4 s, step to the frame on the zoomed rim, two keys (cue, visibility) |
| free-throw makes | 65 | 8 | step to the frame; the camera does not move |

**Rules.**

1. Step frames on the zoomed view of the rim and mark the first frame on which the centre of the ball is below the ring plane.
2. Key what could be seen (the ball through the net, the net moving, both, neither) and whether the make was shown live on the main camera.
3. That the basket counts, for whom and for how many points is the play-by-play. Do not key it.

**Edge cases.**

- A dunk with the arm in front of the ball. Mark the first frame the ball can be seen below the ring and key the cue as net motion.
- The make was shown only in a replay. Key replay_only and leave the frame empty (GP-05).
- A basket waved off after a review. Follow the final ruling; the item is closed without a frame (GP-06).
- The ball rolls round the ring before it drops. The frame is still the first frame its centre is below the ring plane.

**Examples, in words.**

- A three-point shot drops clean. The ball is a blur for two frames at the ring; the make frame is the first on which the centre of the blur is below the ring.

**Skip.**

- a make frame read off a replay (his rule 5): the item keeps visibility replay_only and no frame
- baskets waved off after a review: the label follows the final ruling (his rule 6)
- the hold game G04

**What the tool shows.** Shown to you: session: cuts the clip from the scoring row and the clock map; nothing else. Condition: no frame is pre-filled. A frame proposal opens only after a blind pilot of 30 makes with 0.90 within 1 frame of his. Never shown: a make frame from the detector under test; the bug score change as the make time (it trails by 1.5 to 2.6 s).

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `pbp_row` | int |  | order index of the scoring row; private |
| `period` | int | 0 to 9 |  |
| `make_frame` | int (frame) |  | first frame with the ball centre below the ring plane; +-1 frame |
| `basket_kind` | class | field_goal, free_throw | from the play-by-play |
| `points` | int |  | from the play-by-play; not labelled |
| `visibility` | class | live_on_main_camera, live_on_other_shot, replay_only, not_shown |  |
| `cue_seen` | class | ball_through_net, net_motion, both, neither |  |
| `camera_shot_type` | enum | bench, close_up, commercial, crowd, graphic, main_wide, replay, slow_motion, studio (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |
| `try_state_before` | enum | in_flight, ring_contact (`config/state_machine.yaml`, dimensions.try_in_flight.values) | whether the ball touched the ring before it went through |
| `fps` | number (frames per second) |  | stored per file; the tolerance of 2 frames is 0.067 s at 30 and at 29.97 (K07) |

**How the label is checked.** Agreement: time: share of re-shown make frames within 2 frames of the first mark; the share within 1 frame beside it, which must reach 0.90 for the label to be "itself +-1 frame" (at least 0.95); class: Cohen's kappa of the cue seen and of the visibility class (at least 0.8). Checks that send an item back: CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- The ring plane is judged by eye on the zoomed view. Confirm that one frame either way is what you can do.

## Chapter 15. Timing instants, play-by-play alignment and scorebug lag (GS-STA-02)

Order 15 of 33. Guide version draft-2. Tool: review tool. 861 work items, 2.28 h in all.

**What one label is.** One label is one video frame of an event whose true time is seen or heard: a rebound is secured, a free throw leaves the hand, a whistle starts, the ball is lost. Four tests read these frames. R-SY-02: the video time the system gives each play-by-play event. R-SY-14: how far each scorebug field runs behind the true event; here the label is the frame on which the bug field changes, found by a pixel difference and confirmed by him, paired with the true frame. R-PS-11: the shot clock at the release of a shot, a reading with its two tick frames as in GS-STA-01. R-VI-02: every jump of the game clock across a cut of the recording. R-VA-10 asks that this timing gold exists and that every latency figure cites it. A frame that another set marks is taken from that set and never marked twice.

**The truth of this label.** The frame on which the event is seen or heard, to 1 frame. The anchor of each event type is fixed in the guide: make = ball centre below the ring (GS-STA-03); miss = release (GS-VIS-08); free throw = release; rebound = first frame of control; foul, violation and timeout = whistle onset. The anchor of a live turnover is not settled: the guide proposes the frame the ball is lost and the grammar times the event at the first control frame of the gaining team (config/movement_grammar/ball_actions.yaml, live_ball_turnover t0), which on an intercepted pass is about 15 frames later. Until the owner has confirmed one (guide, chapter timing instants), both frames are marked on a live turnover and the detector is scored on the frame its own definition names.

**Rule and grammar references.** requirements R-SY-02, R-SY-14 and R-VA-10; decision K07.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| new event marks | 361 | 12 | watch 4 s, step to the frame, one key. 197 of the 558 events need no mark |
| score-change frames | 208 | 5 | confirm the proposed frame on a zoomed strip, in the same sitting as the make mark |
| clock-stop frames | 41 | 6 | confirm the frame the clock stops; the whistle is already marked |
| shot-clock reset frames | 41 | 12 | confirm the slot frame; mark the causing event where no set holds it |
| team-foul count frames | 43 | 6 | confirm the frame the count changes |
| timeout count frames | 43 | 10 | confirm the frame the count changes; mark the whistle on the 17 timeouts the event sample does not hold |
| shot clock at the shot | 65 | 8 | confirm the reading and its two tick frames |
| clock discontinuities | 59 | 15 | look at both sides of the cut, key the kind, confirm the two readings |

**Rules.**

1. Mark the anchor frame of the event the play-by-play row names. A rebound is the first frame of control, a free throw is the release, a foul, a violation and a timeout are the whistle onset.
2. For a scorebug field confirm the first frame on which the field shows its new value.
3. For the shot clock at a shot confirm the reading at the release frame and its two tick frames.
4. For a cut of the recording look at both sides, key the kind and confirm the two clock readings.

**Edge cases.**

- The event is not on the live main camera. Key not visible; the item is kept and counted, with no mark.
- Another set already holds the frame (a make, a release, a whistle). Nothing is marked twice.
- The row names an event that did not happen on the film. Key that; it is a play-by-play difference, not a timing label.
- A digit of the bug changes through a fade of several frames. The frame is the first on which the new value can be read.

**Examples, in words.**

- A defensive rebound. The ball comes off the ring, two players tip it, a third pulls it in. The frame is the one on which the third has it in his hands.

**Skip.**

- substitution rows (GS-STA-08)
- events that are not on the live main camera: kept as items, counted per type, not marked
- events seen only in a replay (his rule 5)
- bug fields a broadcast does not show (5 of 33 games show no team-foul text): the field is reported as absent for that game
- the hold game G04

**What the tool shows.** Shown to you: machine readings only: the clock map places the clip of a play-by-play row; a pixel difference on the digit box proposes the bug-change frame; the 1 fps reading proposes the shot-clock value. Condition: no event frame is ever pre-filled. The bug-change proposal opens after 30 blind items with 0.90 within 1 frame of his. Never shown: a play-by-play clock or wall clock as the time of an event; an event time from the system under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `part` | class | pbp_event, bug_lag, shot_clock_at_shot, clock_discontinuity |  |
| `pbp_event_type` | class | made_field_goal, missed_field_goal, free_throw, rebound, foul, turnover, timeout |  |
| `pbp_row` | int |  | order index of the play-by-play row; private |
| `period` | int | 0 to 9 |  |
| `event_frame` | int (frame) |  | the anchor frame of the event; +-1 frame (K07). For a live turnover: the loss frame, until the anchor is confirmed |
| `gain_frame` | int (frame) |  | live turnovers only: the first frame on which a player of the gaining team touches the ball to control it (the deflector's touch when a teammate then secures it). Stored beside the loss frame because the anchor is not settled |
| `event_frame_from` | text |  | this set, or the set the mark is taken from (GS-STA-03, GS-VIS-08, GS-STA-01) |
| `visible` | bool |  | false when the event is not on the live main camera: the item is kept and counted, not marked |
| `camera_shot_type` | enum | bench, close_up, commercial, crowd, graphic, main_wide, replay, slow_motion, studio (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |
| `bug_field` | class | score, game_clock_stop, shot_clock_reset, team_fouls, timeouts |  |
| `bug_change_frame` | int (frame) |  | first frame on which the field shows the new value (start of the digit animation); machine-found, confirmed by him |
| `shot_clock_display` | text |  | shot-clock part: as shown at the release frame |
| `prev_tick_frame` | int (frame) |  | shot-clock part: as in GS-STA-01 |
| `next_tick_frame` | int (frame) |  |  |
| `shot_clock_s` | float (s) |  | derived from the reading and its ticks; not typed by hand |
| `shot_clock_status` | enum | running, stopped, off (`config/state_machine.yaml`, dimensions.shot_clock_status.values) |  |
| `discontinuity_kind` | class | live_play_removed, dead_time_removed, frozen_frames, no_discontinuity |  |
| `clock_before_s` | float (s) |  | cut part: last reading before the cut |
| `clock_after_s` | float (s) |  | cut part: first reading after the cut |
| `cut_frame` | int (frame) |  |  |
| `fps` | number (frames per second) |  | 30.0 on the core files, 29.97 on the replay; stored per file (K07) |

**How the label is checked.** Agreement: time: share of re-shown event frames within 2 frames of the first mark; the share within 1 frame beside it (at least 0.95); reading: share of re-shown bug-change frames and shot-clock readings that are the same (a frame to +-1) (at least 0.995); class: Cohen's kappa of the discontinuity kind (at least 0.8). Checks that send an item back: CC-05 (clock monotone), CC-06 (ticks one second apart), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- The anchor of a live turnover is not settled. The guide proposes the frame the ball is lost (the last frame of control by the losing team); the grammar times the event at the first control frame of the gaining team, which on an intercepted pass is about 15 frames later. Until you confirm one, both frames are marked. Confirm one, or keep both.

## Chapter 16. Ball-control state, possessions and frontcourt status (GS-STA-04)

Order 16 of 33. Guide version draft-2. Tool: review tool. 536 work items, 3.13 h in all.

**What one label is.** R-MD-02 asks the ball-control state on every frame. Nobody labels 400,000 frames, and inside one possession the frames stand or fall together. Truth is a list of CHANGES: the frame on which the state changes and the new state (one of six: one team's ball, the other team's ball, contested, in flight, inbound pending, dead). Contested means no team control by rule 4-9 Art. 4: a jump ball, and a rebound that is tapped or batted until a player secures it. A ball that is loose after control (a fumble, a deflected or muffed pass) is still the ball of the team that had it; the change carries the key loose_after_control. Between two changes every frame is known. 113 possessions of the core games are labelled in full this way, about five changes each. Four smaller parts ride on the same clips or on a still: the attributes of an inbound (side, court half, team), the frame a team gains frontcourt status with the clause that gave it, the basket a team attacks in a half, and the closely-guarded count of a hold.

**The truth of this label.** Team control by NCAA rule 4-9. A team is in control while a player holds or dribbles the ball, while it is passed between teammates (also when the pass is muffed), and during an interrupted dribble or any loose ball (Art. 2; rule 4-24 lists the fumble and the deflected pass as loose balls "even though there is still team control"). It continues until the ball is in flight on a try, an opponent secures control or the ball becomes dead (Art. 3). There is no team control during a jump ball, the tapping of a rebound, a try in flight, and the batting that follows any of these until a player secures control (Art. 4). "In flight" is a try in the air, not a pass. A change mark is good to 2 frames; the row allows 0.2 s (6 frames). Pack 0.1.0 said control "ends with a try, a loose ball or a dead ball": that was wrong for the loose ball.

**Rule and grammar references.** NCAA rule 4-9 (control); config/state_machine.yaml (dimensions team_control, ball_status, try_in_flight, restart_pending); config/vocab/actions_extra.yaml (frontcourt basis); requirements R-MD-02, R-CG-06 and R-MD-26.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| full possessions | 113 | 56 | watch the possession once (about 20 s), set five change marks at 5 s each, key the tempo, key side, half and team of the inbound |
| crossings inside full possessions | 98 | 8 | one more mark and the clause key |
| other crossings | 100 | 14 | a clip from the possession start to 2 s after the centre line: two marks and the clause |
| added inbounds | 109 | 8 | a still of the throw-in: three keys |
| basket attacked | 30 | 5 | one still per half, one key |
| closely-guarded holds | 86 | 20 | find the hold, two marks |

**Rules.**

1. Watch the possession once. Then set a mark on the first frame of every new state and pick the state (one team's ball, the other team's ball, contested, in flight, inbound pending, dead).
2. Team control follows NCAA rule 4-9. It lasts through a pass, an interrupted dribble and any loose ball after control (a fumble, a deflected or muffed pass). It ends when the ball is in flight on a try, when an opponent secures control or when the ball is dead. In flight means a try in the air, never a pass.
3. Contested means no team has control (rule 4-9 Art. 4): a jump ball, a rebound that is tapped or batted, and the batting that follows a try, until a player secures the ball. A ball that is loose after control is not contested: the state stays that team's ball and the stretch gets the key loose after control (GP-01).
4. Example. A dribbler fumbles, the ball rolls for ten frames and an opponent picks it up. The state is the dribbler's team with loose after control until the pick-up, then the other team. The event is a turnover.
5. For a crossing mark the first frame of team control in the backcourt and the first frame with frontcourt status, and pick the clause that gave it.
6. Key the basket a team attacks once per half from the main camera.

**Edge cases.**

- A long rebound is tipped twice before it is secured. Contested from the ring contact to the frame of control.
- A throw-in. Inbound pending from the moment the ball is at the thrower's disposal until it is touched on the court.
- A replay runs over part of the possession. The state is carried through; those frames are left out of the per-frame number.
- A held ball. Dead from the whistle; the next state follows the arrow.
- A dribbler stands with one foot on the centre line. Frontcourt status comes by the clause of the list; pick it, do not judge it by eye alone.

**Examples, in words.**

- A made basket and a quick inbound. Dead on the make frame, inbound pending when the thrower has the ball out of bounds, the other team's ball on the first touch inbounds.

**Skip.**

- frames inside a replay or off the main camera: the state is carried through and the frames are left out of the per-frame number (CC-12)
- possessions cut by a break in the recording
- overtime and the intermission
- the hold game G04

**What the tool shows.** Shown to you: session: the play-by-play gives the order of the states of a possession (rebound, make, foul, turnover) and the clock map places them to a few seconds; the transition type is derived afterwards. Condition: no frame and no contested or in-flight state is pre-filled. Frame proposals open only after a blind pilot of 30 possessions with 0.90 of the session's changes within 0.2 s of his. Never shown: a control state from the tracker under test; the possession cut as the time of a change.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession_ref` | int |  | number of the play-by-play possession cut; private |
| `period` | int | 0 to 9 |  |
| `change_frame` | int (frame) |  | first frame of the new state; +-2 frames |
| `loose_after_control` | bool |  | set on a stretch in which the ball is loose after a team had control (fumble, deflected or muffed pass, interrupted dribble). The control state stays that team's ball until an opponent secures the ball or it is dead (rule 4-9 Art. 2d and 3) |
| `control_state` | enum | msu_ball, opponent_ball, contested, in_flight, inbound_pending, dead (`schema/global_metadata.yaml`, fields.ball_control_state.values) | stored as home / away once the platform change is adopted |
| `team_control` | enum | home, away, none (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `ball_status` | enum | live, dead (`config/state_machine.yaml`, dimensions.ball_status.values) |  |
| `try_in_flight` | enum | in_flight, none, ring_contact (`config/state_machine.yaml`, dimensions.try_in_flight.values) |  |
| `transition_type` | enum | 27 values (`config/state_machine.yaml`, transitions) | derived by the session from the states before and after and the play-by-play row; he sees it only when two types fit |
| `restart_pending` | enum | free_throw, jump_ball, none, throw_in (`config/state_machine.yaml`, dimensions.restart_pending.values) |  |
| `inbound_side` | enum | sideline, baseline (`schema/global_metadata.yaml`, fields.inbound_side.values) |  |
| `inbound_half` | class | frontcourt, backcourt | R-MD-03; no config file holds the two values |
| `inbound_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `tempo_class` | enum | S4a, S4b, S4c (`config/state_machine.yaml`, dimensions.flow_state.values) | primary transition, early offense, half court: one key per possession |
| `possession_kind` | class | plain, scramble | scramble = the play-by-play shows an offensive rebound, a steal, a block or a held ball |
| `control_start_frame` | int (frame) |  | crossing part: first frame of team control in the backcourt |
| `frontcourt_frame` | int (frame) |  | crossing part: first frame with frontcourt status |
| `frontcourt_clause` | enum | ball_floor_contact, ball_player_contact, dribbler_both_feet_and_ball, holder_both_feet, inherited_in_air (`config/vocab/actions_extra.yaml`, state_tags.frontcourt_basis.values) |  |
| `backcourt_count_s` | float (s) |  | derived: frontcourt frame minus control-start frame over the frame rate |
| `basket_attacked_home` | enum | left, right (`config/state_machine.yaml`, dimensions.basket_attacked_home.values) | one label per game and half, as seen on the main camera |
| `hold_start_frame` | int (frame) |  | closely-guarded part: the holder stops his dribble or catches, with a defender within 1.83 m |
| `hold_end_frame` | int (frame) |  | pass, shot, dribble, or the defender leaves |

**How the label is checked.** Agreement: class: Cohen's kappa of the state per frame on the re-shown possessions, with the confusion table of the six states (at least 0.8); time: share of re-shown change, crossing and hold marks within 3 frames (0.1 s, half of what the rows allow) (at least 0.95); count: share of re-shown possessions with the same number of changes (at least 0.95). Checks that send an item back: CC-02 (one ball), CC-07 (legal transitions), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- 113 sampled possessions instead of all 402 of the core games (question OQ-S1 of the state sets).

## Chapter 17. Camera shot type, replays and stat graphics (GS-VIS-11)

Order 17 of 33. Guide version draft-2. Tool: review tool. 3,702 work items, 5.73 h in all.

**What one label is.** Three kinds of label about what the broadcast shows. A frame label: the shot type of one sampled instant (nine classes), and for an instant that is not the main camera, the camera view. A replay segment: its first and last frame, found as a census on six games, because a missed replay is the costly error (a replayed basket must never score twice). A stat graphic: its text, typed out. No census of every camera cut is asked: the other vision sets reject a non-main still at the draw, with one key.

**Rule and grammar references.** config/state_machine.yaml (dimension camera_shot_type); requirements R-VI-03, R-VI-04 and R-SR-10; config/live_state/core.yaml (replay guard).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| shot type of sampled instants | 2,315 | 4 | one key on a 2 s strip |
| camera view of non-main instants | 1,042 | 2 | a second key |
| replay segments | 300 | 20 | confirm the candidate and step to its first and last frame |
| scan of dead-ball time | 3 | 540 | one pass at four times speed over the dead-ball time of each core game |
| stat graphics | 42 | 40 | type the text of one graphic |

**Rules.**

1. For a sampled instant watch the 2 s strip and key the shot type from the nine of the list. If it is not the main wide camera, key the camera view as well.
2. For a replay step to its first and its last frame. The first frame is the first that shows replayed action, after the wipe or the cut.
3. For a stat graphic type its text as shown, line by line.

**Edge cases.**

- A wipe or a logo flies across the picture. The frames of the wipe belong to neither side; the replay starts after it.
- A replay shown in a small window beside the live picture. It is a replay segment and the live picture stays live.
- The main camera zooms in tight during live play. It is still the main camera; the tight zoom is keyed as its pose.
- A second replay follows the first from another angle. Two segments.

**Examples, in words.**

- After a dunk the picture cuts to a baseline angle in slow motion for four seconds and wipes back. One replay segment from the first slow-motion frame to the last frame before the wipe.

**Skip.**

- commercial breaks cut out of the recording: nothing to label
- the hold game G04
- replay segments of the light games

**What the tool shows.** Shown to you: session: a candidate list of replay segments. No shot type and no boundary frame is filled in. Condition: the candidate list is shown; the class of a frame is shown only after a blind pilot of at least 30 instants at 0.90 (protocol.pre_label_policy). The list is trusted on the extra games only if his scan of the core games finds no replay it missed. Never shown: a shot type from the classifier under test.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `label_kind` | class | frame, replay_segment, stat_graphic |  |
| `start_frame` | int (frame) |  | a frame label has start = end |
| `end_frame` | int (frame) |  |  |
| `shot_type` | enum | bench, close_up, commercial, crowd, graphic, main_wide, replay, slow_motion, studio (`config/state_machine.yaml`, dimensions.camera_shot_type.values) |  |
| `camera_view` | enum | backboard_cam, baseline_low, bench, crowd, end_high, graphic, handheld_iso, main_high_side, rail_low, reverse_angle, skycam, studio, unresolved (`config/vocab/actions_extra.yaml`, camera_views.values) | only when the shot type is not main_wide |
| `scorebug_visible` | bool |  |  |
| `graphic_kind` | class | player_stat_line, team_stat_comparison, lineup, score_summary, other |  |
| `graphic_text` | text |  | typed as shown, line by line; stays private |
| `found_by` | class | session_candidate, owner_scan | replay segments: who found it first |

**How the label is checked.** Agreement: class: Cohen's kappa of the shot type between the first key and the blind re-show, with the confusion table (at least 0.8); time: share of re-stepped replay starts within 2 frames (at least 0.95); reading: share of re-typed graphic lines that are identical (at least 0.98). Checks that send an item back: CC-09 (event order), CC-11 (no duplicates).

**For you to confirm.**

- The replay part alone first (about 2 h), the rest after the gate sets (open question OQ-GL-12).

## Chapter 18. Whistles, call latency and audio events (GS-STA-05)

Order 18 of 33. Guide version draft-2. Tool: review tool. 1,404 work items, 3.57 h in all.

**What one label is.** One label is the onset of one referee whistle, marked on a sound picture (spectrogram) of a dead-ball window with the sound playing, good to 0.03 s. A dead-ball window runs from 3 s before the game clock stops to the moment it starts again. Every window of the four timing games is looked at, so the list of whistles is complete inside them: that is what recall and precision need. The same look gives horn onsets with their kind and a flag for arena music. Three smaller parts: the contact frame and the signal frame of 86 calls (whistle latency), 125 single seconds keyed for crowd reaction, and 58 short commentary utterances typed out by hand.

**The truth of this label.** A referee whistle makes the ball dead. So every whistle lies in a window in which the clock is stopped or about to stop, and a detection while the clock runs on is false without any label.

**Rule and grammar references.** requirements R-RF-01 and R-RF-19; config/vocab/fouls.yaml; config/vocab/violations_turnovers.yaml.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| dead-ball windows | 400 | 10 | look at the sound picture of the window with the sound on |
| new whistle marks | 155 | 4 | click the onset; key the reason when no play-by-play row explains it. About 125 of the 280 were marked in GS-STA-02 |
| horn marks | 180 | 4 | click the onset, key the kind |
| music flag | 400 | 2 | one key per window |
| call latency | 86 | 26 | watch 6 s, step to the contact frame, step to the signal frame, key the official |
| crowd seconds | 125 | 8 | listen to 5 s, one key |
| commentary utterances | 58 | 60 | type 10 s of speech |

**Rules.**

1. Look at the sound picture of the window with the sound on. Click the onset of every referee whistle.
2. A whistle of two or three blasts is one whistle; mark the first onset.
3. Key the reason only when no play-by-play row explains the whistle.
4. Click the onset of every horn and key its kind. Key once per window whether arena music or the announcer is playing.
5. For a call item step to the contact frame, then to the first frame of the official's signal, and key which official called it.

**Edge cases.**

- A whistle from the crowd. Mark it with the sound kind crowd whistle; it is a false target for the system.
- Two officials blow almost together. One whistle, the earlier onset.
- A whistle is buried under the horn. Mark it where the whistle band starts on the sound picture; if it cannot be seen there, key unsure.
- A whistle heard under a replay. Mark it; it is left out of the latency part.
- The official who called it is out of the picture. The field stays empty and the item is counted.

**Examples, in words.**

- A drive ends in contact and a whistle. Contact frame on the first touch of body on body, whistle onset from the sound picture, signal frame on the first raised fist.

**Skip.**

- stretches removed from the recording (shortened breaks): nothing to hear
- whistles heard only under a replay or a studio shot: marked, kept, and left out of the latency part
- a whistle from the crowd: kept as sound kind crowd_whistle, it is a false target for the system
- the hold game G04

**What the tool shows.** Shown to you: nobody. The session cuts the windows from the clock map and draws the sound picture; it proposes no onset.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `window_ref` | int |  | number of the dead-ball window in the clock map; private |
| `onset_s` | float (s) |  | video time of the onset, to 0.01 s |
| `sound_kind` | class | referee_whistle, horn, crowd_whistle, other |  |
| `whistle_reason` | class | foul, violation, out_of_bounds, held_ball, timeout, administrative, other | keyed only when no play-by-play row explains the whistle |
| `stoppage` | enum | challenge, foul, held_ball, injury, intermission, none, period_end, review, timeout_media, timeout_team, violation (`config/state_machine.yaml`, dimensions.stoppage.values) | from the play-by-play row where one exists |
| `horn_kind` | class | period_end, shot_clock, substitution_or_timeout, other |  |
| `music_playing` | bool |  | arena music or announcer during the window |
| `contact_frame` | int (frame) |  | latency part: the frame of the contact or of the violation; +-1 frame |
| `signal_frame` | int (frame) |  | latency part: first frame of the official's signal |
| `calling_official` | enum | lead, trail, centre (`config/vocab/officials_mechanics.yaml`, positions) | latency part; empty when he is not in the picture |
| `crowd_reaction` | class | reaction, no_reaction, cannot_tell |  |
| `transcript` | text |  | commentary part: the words of one utterance of about 10 s |

**How the label is checked.** Agreement: time: share of re-shown whistle and horn onsets within 0.03 s of the first mark (one frame; a third of the 0.1 s the row allows); call frames within 2 frames (at least 0.95); count: share of re-shown windows with the same number of whistles (at least 0.95); class: Cohen's kappa of sound kind, horn kind and music flag (at least 0.8). Checks that send an item back: CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- Searching only the stopped-clock windows (question OQ-S4 of the state sets).

## Chapter 19. Screens (atomic tags) (GS-TAC-02)

Order 19 of 33. Guide version draft-2. Tool: review tool. 650 work items, 14.92 h in all.

**What one label is.** Every screen of a sampled possession as one atomic tag, in the owner's own tool and schema: family, type, screener, user, time, the user's read, the screener's action, the exit, the coverage. A combination (Spain, Ram, screen the screener as a set, a stagger, an elevator, a double or double drag) is derived from its atomic tags and is never the type of a tag: each of its screens gets its own single-screen type and the field combination names what it belongs to. The sampling unit is the possession and every screen in it is tagged, so a detector hit with no tag is a false positive and a possession marked "none" counts. A second pass adds a few attribute fields on 200 ball screens.

**Rule and grammar references.** config/movement_grammar/screens.yaml; decision K04; requirements R-ST-02 and R-DF-16; the owner's tagging tool (tag schema msu_screen_tags_v1).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| tagging pass | 450 | 106 | one atomic tag. 500 tags are asked and the 50 he made on G05 are kept, so 450 are new |
| attribute pass | 200 | 30 | six attribute fields and two frame marks on one ball screen he has already tagged |

**Rules.**

1. Tag every screen of the possession as its own tag. A screen is a player who sets his body in the path of a teammate's defender. It counts whether or not it makes contact.
2. A combination (Spain, Ram, screen the screener as a set, a stagger, an elevator, a double or double drag) is never one tag. Tag each screen in it with its own single-screen type and set the field combination; the tool derives the rest. Seven values of the tool's type lists are never the type of a gold tag: stagger, elevator, stsb, stsa, double, ddrag and horns. Horns is an alignment, not a screen.
3. Pick the family first (on-ball, hand-off, off-ball), then the type, the screener, the user and the time.
4. Then the user's read, the screener's action and, for an off-ball screen, the exit.
5. The coverage field says what the screener's defender did: drop, hedge, switch, blitz or none. How the on-ball defender went past the screen (over, under) is his route. Where he stood before the screen is its own field: ice when he stood between the ball and the screen to send the ball away from it. On an iced screen the coverage is still read from the big: ice with the big up at the level is a hedge.
6. A possession with no screen is marked none after the whole possession has been watched.

**Edge cases.**

- A slip. The screener leaves before the screen is set. It is a tag with the action slip. Its time is the frame on which the screener is nearest the user's defender before he leaves.
- A ghost screen. He runs at the ball as if to screen and goes straight on. A tag with the action ghost. Its time is the frame on which he is nearest the user's defender.
- A rejected screen. The user goes away from it. A tag with the read reject.
- A re-screen. Two tags if the screener sets it twice.
- A screen set while the ball is out of bounds. Tagged and reported apart.
- A screen seen only in a replay is not tagged (GP-05).
- A hand-off in which the giver also blocks the defender is one tag of the hand-off family, not a pass and a screen.

**Examples, in words.**

- Spain pick and roll. A high ball screen for the handler, then a back screen on the screener's defender by a third player. Two tags, one on-ball of type high and one off-ball of type back. Nothing is typed for the combination.
- A stagger for a shooter. Two off-ball tags a moment apart with the same user and two screeners. Each tag gets the type of its own screen (down, flare, back or cross, as seen) and both get the combination stagger.

**Skip.**

- possessions without a main-camera view of the half court for most of their length (GS-VIS-11)
- replay footage: a screen seen only in a replay is not tagged (his rule 5)
- the hold game G04
- screens while the ball is out of bounds are tagged but reported apart

**What the tool shows.** Shown to you: nobody for the tag fields. The session cuts the clips, orders the possessions and proposes the start type from the play-by-play.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession` | id |  | possession cut from the play-by-play; the clip runs from the possession start to its end |
| `offense_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `start` | enum | live, trans, blob, slob (pack list possession_start) |  |
| `none` | bool |  | true = he looked at the whole possession and it holds no screen |
| `fam` | enum | on, ho, off (pack list screen_family) |  |
| `type_on_ball` | enum | high, slot, side, stepup, drag, ddrag, double, horns, pistol, flip, empty, logo, gortat (pack list screen_type_on_ball) | when fam is on. In gold never ddrag, double or horns: those are combinations or an alignment (core enums.screen_type_combination) |
| `type_hand_off` | enum | dho, keep, zoom (pack list screen_type_hand_off) | when fam is ho |
| `type_off_ball` | enum | 19 values (pack list screen_type_off_ball) | when fam is off. In gold never stagger, elevator, stsb or stsa: each screen of such a combination gets its own type (core enums.maps.screen_combination_tags) |
| `combination` | enum | stagger, elevator, stsb, stsa, double, ddrag, horns (pack list screen_type_combination) | empty for a single screen; else the combination this screen is one part of |
| `scr` | jersey number |  | the screener; on the roster and on the court (CC-03) |
| `usr` | jersey number |  | the user of the screen |
| `t` | float (s) |  | time in the clip; with it the video time and the game clock |
| `read` | enum | use, reject, refuse, split, snake (pack list screen_read) |  |
| `action` | enum | roll, short, pop, slip, ghost, rescreen (pack list screener_action) |  |
| `exit` | enum | curl, fade, straight, reject (pack list screen_exit) | off-ball screens only |
| `cov` | enum | drop, hedge, switch, blitz, ice, under, over, nocov (pack list coverage_tool) | what the screener's defender did: drop, hedge, switch, blitz or nocov. The tool's other three values describe the on-ball defender and go to the two fields below (OQ-GL-6, accepted 3 Dec 2026) |
| `on_ball_route` | enum | over, under, none (pack list on_ball_route) | how the on-ball defender went past the screen: over, under or none |
| `on_ball_pre` | enum | ice, none (pack list on_ball_pre_position) | ice when the on-ball defender stood between the ball and the screen before it was set (config/movement_grammar/defense.yaml item ice); the coverage of such a screen is still read from the big |
| `coverage_coarse` | enum | contain_drop, show_hedge, two_on_ball, switch (pack list coverage_coarse) | derived by enums.maps.coverage_tool_to_coarse; not typed |
| `screen_frame` | int (frame) |  | attribute pass: the frame of the screen moment, +-1 frame |
| `attributes` | record |  | attribute pass on 200 ball screens: arrival code (R-ST-29), spacing tags of the off-ball attackers (R-ST-30), screen direction (R-PS-15), targeted defender or none (R-ST-33), defensive call gesture seen or not (R-CO-09), the frame of the user's first move (R-CH-03, R-CH-04). Their value lists are fixed in the guide chapter before the pass starts |

**How the label is checked.** Agreement: class: on re-shown possessions: share of screens found both times (same screener and user within 1.0 s); Cohen's kappa of family, type, action and coverage on the screens found both times; raw agreement and the confusion table beside each (at least 0.75); time: share of re-marked screen frames within 2 frames (attribute pass) (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- Split the coverage field into coverage and route (open question OQ-GL-6).
- Eleven of the tool's 35 types have no item of that name in the grammar. Keep the tool's list as it is.
- Half of the sampled possessions are opponent possessions (open question OQ-GL-8).

## Chapter 20. Scheme state per possession (the possession census) (GS-TAC-08)

Order 20 of 33. Guide version draft-2. Tool: review tool. 990 work items, 3.62 h in all.

**What one label is.** Every possession of five games gets one quick look and a few keys: the defense it faces (man, zone with its shape, press with its depth and shape, a junk defense), and whether the scheme changes inside the possession. Between two labelled changes the scheme of every second is known, so this is the scheme state per second without anybody labelling seconds. A press possession also gets the frames the press starts and ends, contain or trap, and what it falls back into. Smaller parts ride on it: the pick-up point class on 106 possessions and its clicked point on 43, and four MSU defensive principles on 106 MSU defensive possessions. Three more keys are set in the same look and cost nothing: break-like, post action seen, lob seen. They are not labels of a test; they tell GS-TAC-09, GS-TAC-06 and GS-TAC-04 where to look.

**Rule and grammar references.** config/movement_grammar/defense.yaml; config/named_spots.yaml (zone and press shapes); requirements R-DF-05, R-DF-12 and R-DF-23.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| census look | 675 | 12 | one possession at double speed and its keys |
| scheme changes | 20 | 15 | one frame and two keys |
| press possessions | 40 | 20 | two frames, shape, policy, fall-back |
| pick-up class | 106 | 4 | one key |
| pick-up points | 43 | 30 | a stepped frame, six landmarks and one point |
| MSU principles | 106 | 20 | one possession watched again, four keys |

**Rules.**

1. Give each possession one look at double speed. Key the defense the offense faces when the ball crosses half court, or at the first pass if it never slows.
2. Man, zone with its shape, press with its depth and shape, or a junk defense. Use the public shape names of the list.
3. Key whether the scheme changes inside the possession. If it does, mark the frame the new shape is first held and what it changes to.
4. For a press mark the frame it starts and the frame it ends, key contain or trap, and what it falls back into.
5. Set the three where-to-look keys in the same look (break-like, post action seen, lob seen).

**Edge cases.**

- A matchup zone and a switching man defense look alike. Where you cannot tell, key unsure; no test reads the row.
- A press after a made free throw that drops into a half-court zone. One possession with a press and a fall-back.
- A possession that is a fast break has no set defense. Key transition.
- The main camera does not show the possession. Key not visible.

**Examples, in words.**

- Five defenders in a two-three shape with nobody following a cutter through the lane. Zone, shape two-three.
- Full-court man pressure after a make, no trap, picked up at the far free-throw line. Press, depth full court, shape man press, policy contain.

**Skip.**

- dead-ball time between possessions
- possessions without a main-camera view: keyed not visible and counted
- the staff names of presses and zones: public shape names only (see cannot_label_yet)
- the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play gives the possession list, the teams and the start type. Condition: nothing the session judges is shown; a scheme proposal opens only after a blind pilot of 30 possessions at 0.90. Never shown: a scheme, a shape or a press name from the session; a default value that he could accept without looking.

**Not labelled yet.**

- MSU's own names for its presses, zones and calls. They are staff vocabulary and staff are excluded for now; gold carries the public shape names of config/named_spots.yaml only.
- Hard against soft, for hedges and switches, as MSU means them (OD-6): see GS-TAC-07.
- The "documented principles" of R-DF-21 are labelled as he reads them from public coaching material, written into the guide before the part opens. Whether MSU staff read them the same way is not known.
- A matchup zone against a switching man defense: where he cannot tell, the row is keyed unsure and no test reads it.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession` | id |  | possession cut from the play-by-play |
| `defense_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `scheme` | code | man, zone, matchup_zone, press, junk, not_set | what the defense is in when the ball crosses half court, or at the first pass of a throw-in. not_set = the shot comes before the defense is set (a break) |
| `zone_shape` | enum | zone_scheme:2-3, zone_scheme:3-2, zone_scheme:1-3-1, zone_scheme:1-2-2, zone_scheme:2-1-2, zone_scheme:1-1-3, zone_scheme:box_and_1, zone_scheme:triangle_and_2, zone_scheme:diamond_and_1 (`config/named_spots.yaml`, layer_counts) | by the shape on the floor; unsure when two shapes fit |
| `press_depth` | enum | press_depth_full, press_depth_three_quarter, press_depth_half_court (`config/named_spots.yaml`, entries) |  |
| `press_shape` | enum | zone_scheme:press_1-2-1-1, zone_scheme:press_1-2-2, zone_scheme:press_1-3-1, zone_scheme:press_2-2-1, zone_scheme:press_41_deny, zone_scheme:press_1-3-1_halfcourt, zone_scheme:press_2-2-1_halfcourt (`config/named_spots.yaml`, layer_counts) | the public shape name, or man_press, or unsure |
| `press_start_frame` | int (frame) |  |  |
| `press_end_frame` | int (frame) |  | the frame the last presser turns to run back, or the ball crosses half court |
| `press_policy` | code | contain, trap |  |
| `press_fall_back` | code | man, zone, none |  |
| `change_inside` | bool |  |  |
| `change_frame` | int (frame) |  | the frame the new shape is first held; R-DF-05 matches within 2 s |
| `change_to` | code | as scheme |  |
| `change_trigger` | code | made_basket, dead_ball, timeout, ball_reversal, pass_to_post, none_seen |  |
| `pickup_class` | enum | frontcourt_start, full_court, half_court, none, three_quarter, top_of_key (`config/vocab/actions_extra.yaml`, pickup_classes.values) |  |
| `pickup_point` | point (m) |  | the handler's feet on the frame the first defender takes him, clicked with six landmarks |
| `high_post_flash_denial` | code | done, not_done, no_chance |  |
| `jump_to_ball` | code | done, not_done, no_chance |  |
| `stack_3v2_rule` | code | done, not_done, no_chance |  |
| `transition_defense_flag` | code | done, not_done, no_chance |  |
| `break_like` | bool |  | where-to-look key for GS-TAC-09 |
| `post_action_seen` | bool |  | where-to-look key for GS-TAC-06 |
| `lob_seen` | bool |  | where-to-look key for GS-TAC-04 |

**How the label is checked.** Agreement: class: Cohen's kappa of scheme, shape, press policy, pick-up class and the four principle keys on re-shown rows, with raw agreement (at least 0.75); time: share of re-marked change and press frames within 2 frames; the test matches at 2 s (at least 0.9); point: median distance between two clicks of one pick-up point, in metres on the floor (at most 0.1). Checks that send an item back: CC-03 (numbers on the roster), CC-07 (legal transitions), CC-08 (named-spot membership), CC-09 (event order), CC-12 (live main camera only).

**For you to confirm.**

- Public shape names only, the pick list frozen after the first 40 possessions (question OQ-T6 of the tactics sets).
- The four MSU principles are written into this chapter from public coaching material before that part opens.

## Chapter 21. Restarts, free throws, throw-ins and out-of-bounds plays (GS-STA-07)

Order 21 of 33. Guide version draft-2. Tool: review tool. 643 work items, 4.13 h in all.

**What one label is.** The item is one restart. For a free throw: who stands in which lane space and who leaves early, and for the routine the frame the shooter gets the ball, the release frame and his dribbles. For a throw-in: who gets the first pass, the frame the ball is at the thrower's disposal and the frame it leaves his hands, and for a frontcourt throw-in the formation and the spot. For a ball out of bounds: who touched it last, on which frame, why, and where it left the court. For a timeout: the set run and the defense shown on the next possession. For the opening tip: the two jumpers. Which restart follows which event, and after which timeout, is the play-by-play; side, court half and team of a throw-in are already in GS-STA-04.

**The truth of this label.** What is seen on the main camera at the restart. Players are named by jersey number against the play-by-play lineup.

**Rule and grammar references.** config/vocab/restarts.yaml; config/state_machine.yaml (dimension restart_pending); requirements R-DT-13, R-DT-14 and R-ST-23.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| free-throw lane spaces | 65 | 40 | read up to seven numbers off the lane, key who leaves |
| free-throw routines | 86 | 20 | two stepped marks and a dribble count |
| first-pass targets | 65 | 8 | one number on a clip that GS-STA-04 already cut |
| throw-in counts | 86 | 18 | two stepped marks |
| formations and spots | 106 | 12 | look at the set-up, two keys |
| after-timeout possessions | 98 | 45 | watch the possession, key the set family and the defense |
| opening tips | 16 | 12 | two numbers |
| out-of-bounds plays | 86 | 22 | watch 5 s, mark the last touch, key the toucher and the cause |
| exit points | 35 | 20 | seven clicks |

**Rules.**

1. For a free throw read the numbers in the lane spaces and key who leaves early. For the routine mark the frame the shooter gets the ball and the release frame, and count his dribbles.
2. For a throw-in mark the frame the ball is at the thrower's disposal and the frame it leaves his hands, and pick who gets the first pass.
3. For a frontcourt throw-in key the formation and the spot.
4. For a ball out of bounds mark the last touch, pick who touched it and why, and click where it left the court.
5. Players are named by number against the lineup of that moment (GP-12).

**Edge cases.**

- A lane space is hidden by the camera angle. Key unseen for that space.
- The restart is not shown because a replay runs over it. Counted and not labelled.
- A technical free throw with an empty lane. The routine part is labelled, the lane part is not.
- The ball goes out off two players at once. Follow the official's call (GP-06).

**Examples, in words.**

- A baseline throw-in under the basket with four players in a line across the lane. Formation line, the spot, at-disposal frame when the official hands the ball over, release frame, first pass to the number who catches it.

**Skip.**

- restarts not shown on the main camera (a replay runs over many throw-ins): counted, not labelled
- lane spaces hidden by the camera angle: the space is marked unseen
- technical free throws with an empty lane, for the lane part
- the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play gives the list of free throws, timeouts and tips, the after-timeout flag and the ten players on the court as the pick list for every jersey number. Condition: nothing the session judges is pre-filled. A class proposal opens only after a blind pilot of 30 items of that class at 0.90. Never shown: a set or formation name from the session (type right on 17 of 41 in the screens pilot); lineups as truth for who stands where.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `restart_method` | enum | division_line_after_halftime_flagrant_review, free_throw, jump_ball, second_half_ap_division_line, throw_in_after_last_ft_made, throw_in_after_score, throw_in_alternating_possession, throw_in_designated_spot, throw_in_point_of_interruption, throw_in_where_ball_went_out (`config/vocab/restarts.yaml`, restart_methods) | from the play-by-play order; not labelled |
| `restart_pending` | enum | free_throw, jump_ball, none, throw_in (`config/state_machine.yaml`, dimensions.restart_pending.values) |  |
| `lane_spot` | class | shooter, low_left, low_right, mid_left, mid_right, high_left, high_right, behind_the_arc |  |
| `player_number` | int |  | jersey number, checked against the lineup (CC-03) |
| `leaves_early` | bool |  | free-throw part: leaks out before the ball meets the ring |
| `receive_frame` | int (frame) |  | routine part: the shooter has the ball |
| `release_frame` | int (frame) |  |  |
| `dribble_count` | int |  |  |
| `at_disposal_frame` | int (frame) |  | throw-in part: the official hands or bounces the ball to the thrower |
| `throw_release_frame` | int (frame) |  |  |
| `first_touch_frame` | int (frame) |  | taken from GS-STA-01 (clock start) where it exists |
| `first_pass_target` | int |  | jersey number |
| `formation` | class | stack, box, line, diamond, other |  |
| `designated_spot` | enum | backcourt_nearest_spot, division_line_sideline_left, division_line_sideline_right, end_line_3ft_outside_lane_left, end_line_3ft_outside_lane_right, sideline_28ft_left, sideline_28ft_right (`config/vocab/restarts.yaml`, designated_spots) |  |
| `oob_cause` | enum | backboard_support, last_touch, over_backboard, player_out_of_bounds, simultaneous_touch, unknown (`config/vocab/actions_extra.yaml`, state_tags.oob_cause.values) |  |
| `last_toucher` | int |  | jersey number and team |
| `touch_frame` | int (frame) |  |  |
| `exit_point` | two numbers (pixel) |  | where the ball crossed the line, with six landmarks on the same frame |
| `set_family` | text |  | after-timeout part: by the schema and guide chapter of GS-TAC-10 |
| `defense_shown` | text |  | after-timeout part: by the schema of GS-TAC-08 |
| `jumper_numbers` | two numbers |  | opening tip |

**How the label is checked.** Agreement: identity: share of re-shown items with the same player in every field (lane spaces, first-pass target, last toucher, jumpers) (at least 1); time: share of re-shown routine, count and touch marks within 2 frames (at least 0.9); class: Cohen's kappa of formation, spot, cause and set family (at least 0.75); point: median distance between two clicks of one exit point, in metres on the floor (at most 0.1). Checks that send an item back: CC-03 (numbers on the roster), CC-08 (named-spot membership), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- The five formation words (stack, box, line, diamond, other).

## Chapter 22. Officials, signals and calls (GS-STA-06)

Order 22 of 33. Guide version draft-2. Tool: review tool. 1,055 work items, 3.64 h in all.

**What one label is.** The item is one call: a whistle with the official who made it, his signal and the foul or violation behind it. 125 calls of the core games are labelled; 86 of them come from GS-STA-05 with contact frame, signal frame and calling official already set. Here he adds the contact mechanism, the signal code, whether contact is seen at all, and whether the play lay in the caller's primary area. Around the calls sit five small parts: the role of each official on 58 stills (lead, trail, centre) with a click on his feet, 106 rotations and post-foul switches, 63 signals that are not calls (three-point attempt, timeout, held ball), 35 block or charge calls with the defender's feet against the restricted-area arc, and the start of 125 visible counts.

**The truth of this label.** What is seen on the main camera. A mechanism or signal that cannot be seen is labelled unseen, never guessed. The foul itself and the player charged are the play-by-play.

**Rule and grammar references.** config/vocab/officials_mechanics.yaml; config/vocab/signals.yaml; config/vocab/fouls.yaml; requirements R-DT-12 and R-RF-11.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| role stills | 58 | 15 | click the feet of each official in view, key the role |
| rotations and switches | 106 | 30 | find the move, mark its start, key the kind |
| call items from the whistle set | 86 | 10 | key the mechanism and the signal code; frames and caller exist |
| new call items | 39 | 24 | watch 8 s, key the caller, the mechanism and the signal code |
| contact-seen key | 125 | 2 | one key per call item |
| primary-area flag | 125 | 4 | one key per call item, by the chart of the guide |
| other signals | 63 | 15 | find the official, mark the signal start, key the code |
| looking through fouls for block or charge | 250 | 6 | one look per foul clip |
| block or charge marks | 35 | 45 | step to the contact frame, click both feet and six landmarks, three keys |
| caller distance clicks | 43 | 20 | click the caller's feet, the contact point and six landmarks |
| count starts | 125 | 13 | find the official, mark the first swing of the arm, key the kind |

**Rules.**

1. One item is one call. Key the contact mechanism and the signal code from the lists, and whether contact can be seen at all.
2. What cannot be seen is keyed unseen, never guessed (GP-13). The foul and the player charged are the play-by-play.
3. On a role still click between the feet of each official in view and key lead, trail or centre.
4. For a block or charge call step to the contact frame and click both feet of the defender and six landmarks.

**Edge cases.**

- Only two of the three officials are in the picture. Label the two.
- A double whistle. The calling official is the one who reports the foul to the table.
- A call that the play-by-play does not list. Label it and key the row as missing.
- A replay may be watched to decide the mechanism; the frames are marked on the live footage (GP-05).

**Examples, in words.**

- A defender slides under a driver and both fall. The trail official signals a block. Call kind personal foul, mechanism from the list, signal code block, contact seen.

**Skip.**

- calls and signals seen only in a replay (his rule 5); he may watch the replay to decide a mechanism, the frames are marked on live footage
- officials outside the picture: the role or caller stays empty and the item is counted
- stills without six landmarks, for any distance
- the hold game G04

**What the tool shows.** Shown to you: nobody for classes, frames and roles. The play-by-play gives the list of fouls and the player charged.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `call_ref` | int |  | the whistle of GS-STA-05 this call belongs to; private |
| `call_kind` | class | personal_foul_no_shots, shooting_foul, offensive_foul, violation |  |
| `foul_class` | enum | 25 values (`config/vocab/fouls.yaml`, classes) | from the play-by-play where it says so |
| `contact_mechanism` | enum | 37 values (`config/vocab/fouls.yaml`, contact_mechanisms) | R-RF-11: one of the 37, or unseen |
| `violation` | enum | 58 values (`config/vocab/violations_turnovers.yaml`, violations) |  |
| `signal_code` | enum | 63 values (`config/vocab/signals.yaml`, signals) | R-RF-04 and R-RF-12: one of the 63 codes, or unseen |
| `signal_frame` | int (frame) |  |  |
| `official_role` | enum | lead, trail, centre (`config/vocab/officials_mechanics.yaml`, positions) |  |
| `official_feet` | two numbers (pixel) |  | a click between his feet; metres come from the landmarks of the same still |
| `contact_point` | two numbers (pixel) |  | distance part: the floor point under the contact |
| `in_primary_area` | bool |  | R-RF-16: by the manual chapter of the guide; the owner is the only labeller |
| `contact_seen` | class | contact, no_contact, cannot_see | R-RF-14; private, never published (D22) |
| `rotation_kind` | enum | foul_switch, free_throw_positions, rotation, throw_in_administration, transition_switch (`config/vocab/officials_mechanics.yaml`, rotations_and_switches) |  |
| `rotation_frame` | int (frame) |  | the lead starts across the lane, or the switch after a foul report begins |
| `defender_feet` | class | inside, on_the_line, outside | block or charge part |
| `defender_feet_points` | four numbers (pixel) |  | both feet at the contact frame |
| `secondary_defender` | bool |  |  |
| `count_kind` | enum | backcourt_count, closely_guarded_count, free_throw_count, three_second_count, throw_in_count (`config/vocab/officials_mechanics.yaml`, counts_officials_make) |  |
| `count_start_frame` | int (frame) |  | first frame of the visible arm count |

**How the label is checked.** Agreement: class: Cohen's kappa of mechanism, signal code, role and contact seen, each on the re-shown call items (at least 0.75); identity: share of re-shown calls with the same calling official (at least 1); time: share of re-shown rotation and count-start marks within 0.3 s (at least 0.9); point: median distance between two clicks of one official's feet, in metres on the floor (at most 0.1). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- No label of this set is made until the officials' manual chapter (roles, primary areas, rotations) is written into this guide (question OQ-S5 of the state sets).

## Chapter 23. Ball actions (passes, drives, shots, dribble moves) (GS-TAC-04)

Order 23 of 33. Guide version draft-2. Tool: review tool. 1,026 work items, 3.87 h in all.

**What one label is.** Three passes over film. (1) The chain pass: on 60 sampled chances he tags every pass (passer, receiver, role, height, hands, delivery, no-look) and on 144 chances every drive (driver, start frame, direction, side, hand, result), the number of ball reversals and the frame of the first paint touch. Because every pass and drive of a sampled chance is tagged, a detector hit with no tag is a false positive. (2) The shot pass: 270 shots from the play-by-play list, 135 jump shots and 135 layups or dunks, each with shot family, footwork or finish subtype and shooting hand. (3) The dribble pass: 100 touches with three or more dribbles, every move in them typed. Fakes and lobs are marked where he sees them; they are too rare to size. That a shot was taken, made or missed, by whom and for how many points is the play-by-play.

**Rule and grammar references.** config/movement_grammar/ball_actions.yaml; config/vocab/actions_extra.yaml; requirements R-EV-02, R-EV-05, R-EV-06 and R-EV-07.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| chain-pass chances watched | 60 | 20 | one chance watched once |
| pass tags | 175 | 12 | two picks from five and four keys |
| drive-scan chances watched | 84 | 20 | one further chance watched for drives |
| drive tags | 86 | 15 | driver, a stepped start frame and four keys |
| reversal counts | 86 | 3 | one number |
| paint touch frames | 60 | 8 | one stepped mark |
| shot items | 270 | 14 | family, footwork or subtype, hand |
| dribble moves | 149 | 15 | type and a stepped frame |
| fakes | 36 | 20 | kind, reaction and two frames |
| lobs | 20 | 10 | passer, receiver, result |

**Rules.**

1. On a chain-pass chance tag every pass with passer, receiver, role, height, hands and delivery. On a drive-scan chance tag every drive with driver, start frame, direction, side, hand and result.
2. A drive is a dribble attack toward the basket that gets past, or tries to get past, the on-ball defender. A dribble that only moves the ball along the perimeter is not a drive.
3. A hand-off is a screen tag, never a pass.
4. On a shot item key the shot family, the footwork or the finish subtype and the shooting hand. That the shot was made or missed is the play-by-play.
5. No-look is judged by the torso and the head as a whole, never by the face.

**Edge cases.**

- A pass that is tipped and still reaches a teammate. One pass to the player who ends with it; the tip is a deflection of the hustle chapter.
- A drive that ends in a foul. The result foul drawn comes from the play-by-play; tag the rest.
- A shot fake is tagged where you see one, with the defender's reaction. Fakes are reported, never scored.
- A lob is tagged with passer, receiver and result where you see one.

**Examples, in words.**

- A wing catches, drives baseline with his left hand, draws a second defender and passes to the opposite corner. One drive tag (baseline, left, result pass) and one pass tag (role kick-out).
- A catch on the move into a one-foot finish off the glass with the right hand. Shot family layup, its subtype, right.

**Skip.**

- hand-offs: screen tags of GS-TAC-02
- release height, ball speed, arc: no height truth on film (core out_of_scope R-CG-11, R-MM-04)
- pass speed, distance and lane openness: computed from tracks
- replay footage; chances without a main-camera view
- the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play gives the shot list with shooter, result and the provider's shot word, and the ten players on the court as the pick list for every jersey number. Condition: no pass, drive, type, subtype or frame is proposed. A class proposal opens only after a blind pilot of 30 items of that class at 0.90. Never shown: a pass role or a dribble-move type from the session (exact screen type was right on 17 of 41); the provider's shot word as the shot family: it is a sampling aid; a frame.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `chance` | id |  | chance cut from the play-by-play (a new chance after an offensive rebound) |
| `item_kind` | code | pass, drive, chance_counts, shot, dribble_move, fake, lob |  |
| `passer` | jersey number |  |  |
| `receiver` | jersey number |  |  |
| `pass_role` | enum | skip_pass, swing_pass, entry_pass, kick_out, dump_off, ba_outlet_pass, lob_pass, throw_in_pass (`config/movement_grammar/ball_actions.yaml`, items) | or none. A hand-off is a screen tag of GS-TAC-02, not a pass |
| `pass_height` | code | chest, bounce, overhead, lob, tap, unresolved | the outputs of the item pass_height_type plus lob and tap of R-EV-02. The row's 11 types mix role and height; the label keeps them apart |
| `hands` | enum | one, two (`config/vocab/actions_extra.yaml`, pass_delivery.hands) |  |
| `delivery` | enum | from_hold, off_dribble, one_touch (`config/vocab/actions_extra.yaml`, pass_delivery.delivery) |  |
| `no_look` | bool |  | by the torso, never by the face (R-EV-26) |
| `driver` | jersey number |  |  |
| `drive_start_frame` | int (frame) |  | the frame of the first dribble of the drive, good to 3 frames |
| `drive_direction` | code | baseline, middle, top, straight | the labels of the item drive_direction |
| `drive_side` | code | left, right, straight |  |
| `drive_hand` | code | left, right, both, not_visible | R-PS-14; whether it is his strong hand comes from the shooting-hand field |
| `drive_result` | code | shot, kick_out_pass, dump_off_pass, other_pass, turnover, reset, continue | the labels of the item drive_outcome; a foul drawn is the play-by-play |
| `reversals` | int |  | ball reversals of the chance, by the rule of the item ball_reversal |
| `first_paint_touch_frame` | int (frame) |  | first frame the holder stands in the lane with the ball, or none |
| `shot_family` | code | catch_and_shoot, pull_up, post_up, putback, other | R-EV-07; the grammar items catch_and_shoot, pull_up, held_jumper and post_up are scored against it |
| `shot_footwork` | enum | drift_forward, fade, hop, one_two_step, set_feet, sidestep, spin, step_back, turnaround, unresolved (`config/vocab/actions_extra.yaml`, shot_footwork.values) | jump shots |
| `finish_subtype` | enum | alley_oop_finish, dunk_one_hand, dunk_two_hand, euro_step, finger_roll, floater_runner, hop_step, power_two_foot, putback_tip, reverse, scoop, standard, unresolved, up_and_under (`config/vocab/actions_extra.yaml`, finish_subtypes.values) | layups and dunks |
| `shooting_hand` | code | left, right, not_visible |  |
| `dribble_move` | code | crossover, between_legs, behind_back, hesitation, spin, retreat | the six of R-EV-05 |
| `dribble_move_extra` | enum | half_spin, in_and_out, pound, push, snatch_back (`config/vocab/actions_extra.yaml`, dribble_moves_extra.values) | the five of R-EV-23 |
| `move_frame` | int (frame) |  |  |
| `fake_kind` | enum | head_or_shoulder_fake, jab_step, jump_fake, pass_fake, rocker_step, shot_fake (`config/vocab/actions_extra.yaml`, fakes.values) |  |
| `fake_reaction` | enum | closed_out, left_feet, no_reaction, not_visible, rose, shifted (`config/vocab/actions_extra.yaml`, defender_reactions.values) |  |
| `fake_frame` | int (frame) |  |  |
| `reaction_frame` | int (frame) |  |  |

**How the label is checked.** Agreement: class: Cohen's kappa of pass role, shot family, footwork, finish subtype and dribble-move type on re-shown items, with the confusion tables; on re-shown chances the share of passes and drives found both times (at least 0.75); identity: share of re-shown passes and drives with the same players (at least 1); count: share of re-shown chances with the same reversal count (at least 0.9); time: share of re-marked drive, paint-touch and move frames within 2 frames (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-07 (legal transitions), CC-09 (event order), CC-10 (official counts), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- Where a drive starts when the player catches on the move (first dribble, per the anchor table).

## Chapter 24. Cuts and movement primitives (GS-TAC-03)

Order 24 of 33. Guide version draft-2. Tool: review tool. 1,459 work items, 6.56 h in all.

**What one label is.** One label is one off-ball movement of one attacker: the player, the kind (a cut or a relocation word of the cuts family), the frame he starts to go, the frame he arrives or stops, what set it off, and whether he changed direction hard. The sampling unit is a focal player in a possession: the tool marks one attacker and he tags every cut and relocation of that player from the start of the possession to its end. Because everything of the focal player is tagged, a detector hit on him with no tag is a false positive. Two cheap parts ride beside it: a two-second window of one player keyed with how he moves (forward run, slide, crossover run, backpedal), and later a blind audit of detector hits for the fifteen named cuts. Speed bands (jog, run, sprint) are not labelled: film gives no speed truth.

**Rule and grammar references.** config/movement_grammar/cuts.yaml; config/movement_grammar/kinematics.yaml; config/named_spots.yaml; requirements R-ST-01, R-ST-28 and R-PL-20.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| focal players | 167 | 70 | one possession watched for one player, about three tags |
| shared primitive marks | 42 | 10 | one mark with two players and a frame |
| locomotion windows | 500 | 5 | one key on a 2 s loop |
| hit audit | 750 | 12 | one clip with the player marked, one pick |

**Rules.**

1. Watch the one attacker the tool marks from the start of the possession to its end. Tag every cut and every relocation he makes.
2. Each tag has the kind, the frame he starts to go, the frame he arrives or stops, what set it off, and whether he planted and changed direction hard.
3. A cut goes toward the basket or through the lane. A relocation changes his spot on the perimeter (lift, drift, shake, fill).
4. If he makes no move in the whole possession, key none.
5. In a locomotion window key how the marked player moves (forward run, slide, crossover run, backpedal), or other.

**Edge cases.**

- He has the ball. His moves are drives and dribbles, not cuts.
- He sets or uses a screen. That is a screen tag; the run off the screen is a cut only if it goes on past the screen.
- A jog back on defense or a walk to a spot is not a tag.
- Two kinds fit (a back cut that becomes a baseline cut). Take the kind of the start and say the other in the note.

**Examples, in words.**

- A wing denied on the catch plants his outside foot and goes behind his defender to the rim. One tag of kind back cut, trigger denial, hard change of direction yes.
- The corner player rises to the wing as the ball is driven baseline. One tag of kind lift, trigger the drive.

**Skip.**

- the player with the ball: his moves are drives and dribbles (GS-TAC-04)
- screen setting and screen use: they are screen tags (GS-TAC-02)
- speed bands and top speed: no film truth (core out_of_scope R-DT-08, R-PC-05)
- possessions without a main-camera view for most of their length; replay footage
- the hold game G04

**What the tool shows.** Shown to you: nobody for the kind and the frames. The session cuts the clips, draws and marks the focal player and offers the pick list. Never shown: the kind of a cut; an onset or end frame; the detector's class in the hit audit.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession` | id |  | possession cut from the play-by-play; the clip runs from its start to its end |
| `focal_player` | jersey number |  | drawn by the tool among the four attackers without the ball at the start; on the roster and on the court (CC-03) |
| `none` | bool |  | true = he watched the focal player for the whole possession and he made no cut or relocation |
| `kind` | enum | 33 values (`config/movement_grammar/cuts.yaml`, items) | one key per kind; "other" is a free-text note |
| `named_cut` | enum | 15 values (`config/vocab/actions_extra.yaml`, cuts_named.values) | the fifteen cuts of R-ST-28; the pick list of the hit audit |
| `onset_frame` | int (frame) |  | the frame he starts to go. The grammar matches at 0.5 s, so a mark good to 3 frames is enough |
| `end_frame` | int (frame) |  | the catch, or the frame he stops or settles |
| `trigger` | code | own_pass, pass_by_others, catch_by_teammate, drive_start, ball_screen, paint_touch, none | the trigger kinds of the cuts family (item cu_triggers) |
| `hard_change_of_direction` | bool |  | he plants and turns by about 45 degrees or more at speed (R-PL-20); the angle and the speed are the tracker's |
| `result` | code | catch, no_catch, shot |  |
| `shared_primitive` | code | fake_dho, dribble_at, weave | marked for the whole team in the same possession, with the two players and the frame (R-ST-18). The other shared primitives are screen tags of GS-TAC-02 |
| `locomotion` | enum | backpedal, crossover_run, defensive_slide, forward_run (`config/vocab/actions_extra.yaml`, movement_direction_classes.primitives) | window part: how the marked player moves in a 2 s window |
| `locomotion_other` | bool |  | window part: he stands, walks or the window mixes two ways of moving (the grammar stores no segment under 0.40 s) |
| `audit_pick` | code | one of the fifteen named cuts, or none_of_these | audit part: he sees the clip with the player marked and picks the cut. The detector's own class is not shown |

**How the label is checked.** Agreement: class: on re-shown focal players: share of moves found both times (same player within 0.5 s); Cohen's kappa of the kind on those; kappa of the locomotion class and of the audit pick (at least 0.75); time: share of re-marked onset frames within 2 frames; the test itself matches at 0.5 s (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- One focal player per possession instead of all ten (question OQ-T3 of the tactics sets).

## Chapter 25. Transition phases, numbers and roles (GS-TAC-09)

Order 25 of 33. Guide version draft-2. Tool: review tool. 248 work items, 4.19 h in all.

**What one label is.** One item is one live change of possession: a defensive rebound, a steal, a blocked shot recovered, or a quick inbound after a made basket. Every item gets the frame the new team secures the ball, the class (primary break, early offense, half court), the numbers at the secure moment and whether a numbers advantage was there and was used. An item that is a break gets the full record: where it ends and why, six phase frames, who fills which lane, the numbers at one more second, and for the defense who stops the ball, who is last back, who protects the rim, when it is set, and for two defenders the frame they are back and whether they started late. Two small parts: at 64 of the missed shots that start an item, whether two of the shooting team's players crash or retreat; and every break stopped by a foul, with the clear-path flag.

**Rule and grammar references.** config/movement_grammar/transition.yaml; requirements R-TR-08, R-TR-09 and R-TR-16.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| changes that are not breaks | 86 | 25 | secure frame, class, two counts, opportunity |
| breaks | 86 | 140 | the full record: eight frames, five roles, five picks, two counts, two get-back defenders |
| crash or retreat | 64 | 12 | one missed shot, two attackers, one key each |
| foul-stopped breaks | 12 | 10 | one flag |

**Rules.**

1. One item is one live change of possession. Mark the frame the new team secures the ball and key the class from what the players do, not from the clock (primary break, early offense, half court).
2. Count the attackers level with or ahead of the ball and the defenders between the ball and their rim at the secure frame. Key whether a numbers advantage was there and whether it was used.
3. For a break mark the phase frames (outlet catch, half court, inside the arc, paint touch, first action, first shot or pull-back) and pick who fills each role.
4. For the defense pick who stops the ball, who is last back and who protects the rim, and mark the frame it is set.

**Edge cases.**

- A break is stopped by a foul. Key the end reason and the clear-path flag.
- The handler pulls the ball back out. The break ends on the pull-back frame.
- A leak-out. The player was already running before the secure frame; count him where he is at that frame.
- The camera leaves the break for most of its length. Not labelled.

**Examples, in words.**

- A steal at the top and a two-on-one. Class primary break, two attackers, one defender, opportunity yes, used yes, end reason shot at the rim.

**Skip.**

- changes of possession after a dead ball that is not a made basket
- breaks that leave the main camera for most of their length; replay footage
- get-back and arrival speeds: positions, not labels
- the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play gives the list of rebounds, steals and blocks, the start type, the players on the court and the foul that stops a break. Condition: no class, frame, role or count is proposed. A proposal opens only after a blind pilot of 30 items at 0.90. Never shown: the stratum (break-like or other) shown as a class; a role or a lane from the session; a secure frame from the play-by-play clock: it is late and to the second.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession` | id |  |  |
| `start_type` | code | defensive_rebound, steal, live_turnover, blocked_shot_recovered, made_basket_quick_inbound | from the play-by-play, corrected by him |
| `secure_frame` | int (frame) |  | first frame of the gainer's sustained hold: the t0 of the item possession_change |
| `transition_class` | code | primary, early, half_court | R-TR-09: from the state, not from the clock |
| `attackers_at_secure` | int |  | attackers level with or ahead of the ball |
| `defenders_at_secure` | int |  | defenders between the ball and their rim |
| `opportunity` | bool |  | a numbers advantage at the secure moment (R-TR-16) |
| `choice` | code | pushed, pulled_back, no_opportunity |  |
| `end_frame` | int (frame) |  |  |
| `end_reason` | code | shot, foul, turnover, defense_set, pull_back, dead_ball |  |
| `outlet_catch_frame` | int (frame) |  |  |
| `cross_half_frame` | int (frame) |  |  |
| `inside_arc_frame` | int (frame) |  |  |
| `paint_touch_frame` | int (frame) |  |  |
| `first_action_frame` | int (frame) |  |  |
| `first_shot_frame` | int (frame) |  | the release frame, or the pull-back frame when no shot comes |
| `role` | enum | push, rim_run, wing_lane_run, middle_lane_run, corner_fill, leak_out, trailer (`config/movement_grammar/transition.yaml`, items) | one jersey number per role that is filled; left and right lane apart |
| `numbers_frame` | int (frame) |  | one more second of the break, drawn by the tool, with the two counts |
| `stops_ball` | jersey number |  |  |
| `last_back` | jersey number |  |  |
| `rim_protector` | jersey number |  |  |
| `defense_set_frame` | int (frame) |  | first frame every attacker is guarded or helped, or none before the shot |
| `cross_match` | bool |  |  |
| `get_back_defender` | jersey number |  | two per break, drawn by the tool |
| `get_back_frame` | int (frame) |  | first frame he is between the ball and his rim, inside his half |
| `late_get_back` | bool |  | he stands or watches for more than about 1.5 s while the ball is advanced (R-DF-26) |
| `clear_path` | bool |  | foul-stopped breaks: no defender between the ball and the rim at the foul |
| `crash_attacker` | jersey number |  | two players of the shooting team per missed shot, drawn by the tool |
| `crash_decision` | code | crash, retreat, hold | the classes of the item shot_rebound_decision |

**How the label is checked.** Agreement: class: Cohen's kappa of the class, the opportunity flag, the late flag and the crash decision on re-shown items, with the confusion tables (at least 0.75); time: share of re-marked secure, end and phase frames within 2 frames (at least 0.9); identity: share of re-shown breaks with the same players in every role and defensive pick (at least 1); count: share of re-shown seconds with the same two counts (at least 0.9). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-07 (legal transitions), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- Late get-back means standing or watching for more than about 1.5 s while the ball is advanced. Confirm the 1.5 s.

## Chapter 26. Matchups, help, switches and closeouts (GS-TAC-07)

Order 26 of 33. Guide version draft-2. Tool: review tool. 792 work items, 3.83 h in all.

**What one label is.** Six parts. (1) Defender instants: the tool marks one defender at one instant of half-court play and shows 3 s around it. He keys whom the defender guards (or nobody, in a zone), what the defender is doing (on the ball, denying, in the gap, in help), how many passes his man is from the ball, and who protects the rim at that instant. Matchups are stored per second as intervals; an instant is one second of one such interval. (2) Pass reactions: on 125 passes of GS-VIS-08, who closes out and the frame he starts to move. (3) Switches: on 106 screens he tagged as switched, whether the switch was clean or late. (4) Tags: on 125 ball screens, whether a help defender tags the roller and who. (5) Shots: on 86 rim attempts the rim defender, on 106 jump shots whether the defender steps into the landing space, on 35 of them the landing point. (6) A focal defender in 59 possessions: every help action he makes, in the words of the defense family.

**Rule and grammar references.** config/movement_grammar/defense.yaml; config/named_spots.yaml (defender roles); decision K16; requirements R-DF-01 and R-DF-08.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| defender instants | 150 | 20 | a 3 s clip, two picks and two keys |
| pass reactions | 125 | 20 | the closer and one stepped frame |
| switch timing | 106 | 10 | one key on a screen he tagged |
| screen tags | 125 | 8 | one flag and one pick |
| rim defender | 86 | 6 | one pick on a shot item already open |
| landing flag | 106 | 5 | one key on a shot item already open |
| landing points | 35 | 30 | a stepped frame, six landmarks and one point |
| focal defenders | 59 | 70 | one possession watched for one defender, about three tags |

**Rules.**

1. At a defender instant pick whom the marked defender is responsible for at that second, or nobody. A matchup is the man he guards, not the attacker nearest to him.
2. Key what he is doing (on the ball, denying, in the gap, in help) in the words of the spot dictionary, and how many passes his man is from the ball.
3. On a pass reaction pick the defender who closes out and mark the frame he starts to move.
4. On a switched screen key clean (both defenders have their new man before he gains an advantage) or late.
5. The label says what the defender did, never whether it was his assignment.

**Edge cases.**

- A zone. The guarded attacker is nobody; the role and the rest are still keyed.
- A double team. Both defenders have the handler; each gets the role double.
- A defender is lost (no man, not in help). Key nobody and the role lost.
- Hard against soft, for switches and hedges, is not labelled. It has no agreed meaning yet.

**Examples, in words.**

- The ball is on the right wing. The marked defender stands with one foot in the lane, his man in the left corner. Guarded attacker the corner player, role help, two passes away.

**Skip.**

- hard against soft switches and hedges by a staff name: no agreed definition (see cannot_label_yet)
- closeout distance and speed: positions, not labels (gate G8)
- transition defense: GS-TAC-09
- post defense: GS-TAC-06
- replay footage; the hold game G04

**What the tool shows.** Shown to you: nobody. The tool draws and marks the defender and offers the five attackers on the court as the pick list (play-by-play lineups). Never shown: the guarded attacker; the nearest attacker shown as a hint: nearest is the naive rule the matchup model is tested against; an onset frame; clean or late.

**Not labelled yet.**

- Hard against soft switch. The defense family holds a geometric rule for it, and the owner decision of 25 Oct (OD-6) keeps the meaning open until MSU staff agree. Staff are excluded for now, so no gold label carries it. What is labelled: that a switch happened (GS-TAC-02) and whether it was clean or late.
- The 13 fine ball-screen coverages by MSU's own names. Gold carries the eight values of his tool; the fine classes are scored through the K04 gate of GS-TAC-02 only.
- Help rules that depend on the scouting report (whom to leave, whom to stay with). The label says what the defender did, never whether it was his assignment.
- Matchups by "coach labels" and agreement between two coaches (R-MD-27, the defense family). There is one labeller; his self-agreement and his agreement with the session stand in (OQ-GL-7).

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | code | defender_instant, pass_reaction, switch, screen_tag, rim_attempt, jump_shot, focal_defender_event |  |
| `defender` | jersey number |  | drawn and marked by the tool |
| `instant_frame` | int (frame) |  | drawn by the tool; the truth is for the second that holds it |
| `guarded_attacker` | jersey number |  | or none (zone, lost, double). A matchup is who he is responsible for, not who is nearest |
| `defender_role` | enum | on_ball, deny, gap_one_pass, help_two_passes, double, lost, none (pack list defender_role) | in the words of config/named_spots.yaml: deny_on_the_line, gap_one_pass, help_position. double = one of two defenders on the ball; lost = he has no man and is not in a help position |
| `passes_away` | code | 0, 1, 2 | of the guarded attacker from the ball (entries one_pass_away, two_passes_away) |
| `rim_protector` | jersey number |  | the defender under or nearest the rim who is there to protect it, or none |
| `closer` | jersey number |  | pass reactions: the defender who closes out on the receiver |
| `onset_frame` | int (frame) |  | first frame the closer moves toward the receiver. The pass release frame is GS-VIS-08 |
| `switch_timing` | code | clean, late | clean = both defenders have their new man before he gains an advantage; late = an attacker is open or ahead for a moment. Pre, on time, late and very late of the grammar are measured in seconds, not labelled |
| `tagger` | jersey number |  | the help defender who bumps or steps to the roller, or none |
| `rim_defender` | jersey number |  | the defender between the shooter and the rim at release, or none (R-VL-17) |
| `landing_encroached` | bool |  | a foot of the nearest defender is in the shooter's landing space when he lands. Never a foul |
| `landing_point` | point (m) |  | the shooter's feet at landing, clicked with six landmarks |
| `event_kind` | enum | closeout, stunt, dig, help_and_recover, recover, sink, jump_to_ball, deny, rotate, switch, x_out, tag, trap, step_release (`config/movement_grammar/defense.yaml`, items) | focal defender part |
| `event_frame` | int (frame) |  | the frame the action starts; the grammar matches at 0.5 s |
| `event_attacker` | jersey number |  |  |

**How the label is checked.** Agreement: class: Cohen's kappa of defender role, passes away, switch timing, the flags and the event kind on re-shown items, with raw agreement (at least 0.75); identity: share of re-shown instants with the same guarded attacker and rim protector; of re-shown items with the same closer, tagger and rim defender (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1). Checks that send an item back: CC-01 (five per team), CC-03 (numbers on the roster), CC-09 (event order), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- Clean or late only, hard and soft left open (question OQ-T7 of the tactics sets).

## Chapter 27. Post touches, seals and post defense (GS-TAC-06)

Order 27 of 33. Guide version draft-2. Tool: review tool. 88 work items, 0.86 h in all.

**What one label is.** One item is one post action: a post touch (a catch with the back or the side to the basket near the lane) or a seal that got no pass. For the offense: who, the catch frame, whether he sealed before it and from which frame, and the kind in the words of the bigs family. For the defense: who guards him, the position at the catch (front, three-quarter, behind), whether a second defender doubles, from where and on what trigger, and when the post is fronted whether a weak-side helper covers the lob and whether a lob is thrown. Every post action of the possessions that the possession census (GS-TAC-08) flags is labelled, on five games. Roll, pop, slip, short roll and ghost are screener actions and are tagged in GS-TAC-02.

**Rule and grammar references.** config/movement_grammar/bigs.yaml; requirements R-ST-40, R-DF-07b and R-DF-29.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| post actions | 88 | 35 | one post touch or seal |

**Rules.**

1. One item is a post touch (a catch near the lane with the back or the side to the basket) or a seal that got no pass.
2. Mark the catch frame and, if he sealed first, the frame the seal starts. Pick the kind in the words of the bigs family.
3. For the defense key the position at the catch (front, three-quarter, behind), whether a second defender doubles, from where and on what.
4. When the post is fronted key whether a weak-side helper covers the lob and whether a lob is thrown.

**Edge cases.**

- A guard posts up. It is a post touch; the chapter is about the action, not the position.
- A catch at the elbow facing the basket is not a post touch.
- A roll, a pop, a slip, a short roll and a ghost are screener actions of the screens chapter.
- A double that arrives after he has passed out is not a double.

**Examples, in words.**

- A big seals his man under the rim on the weak side and is not passed to. A seal item with touch false, seal start frame and defense position behind.

**Skip.**

- screener actions (roll, pop, slip, short roll, ghost): GS-TAC-02
- the rim run and the trailer of a break: GS-TAC-09
- the crash to the offensive glass and the box-out: GS-TAC-05 and GS-TAC-09
- replay footage; the hold game G04

**What the tool shows.** Shown to you: nobody. The session opens the flagged possessions and offers the pick lists. Never shown: the defense position; a double-team flag; a frame.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `possession` | id |  |  |
| `post_player` | jersey number |  |  |
| `kind` | enum | big_post_up, post_seal, seal, duck_in, high_low, roll_into_post, screener_post_action (`config/movement_grammar/bigs.yaml`, items) |  |
| `touch` | bool |  | false = a seal that got no pass (R-ST-40 keeps touch and seal apart) |
| `catch_frame` | int (frame) |  |  |
| `seal_start_frame` | int (frame) |  | first frame he holds the defender on his back or hip, or none |
| `post_defender` | jersey number |  |  |
| `defense_position` | enum | post_full_front, post_three_quarter_high, post_three_quarter_low, post_behind (`config/named_spots.yaml`, entries) | at the catch; for a seal, when the passer looks in |
| `double_team` | bool |  |  |
| `doubler` | jersey number |  |  |
| `double_origin` | code | top, baseline, strong_side_wing, weak_side | R-DF-07b |
| `double_trigger` | code | on_catch, first_dribble, turn |  |
| `double_arrival_frame` | int (frame) |  |  |
| `lob_help_present` | bool |  | only when fronted: a weak-side defender near the rim or the line from the rim to the post |
| `lob_helper` | jersey number |  |  |
| `lob_thrown` | bool |  | its result is the play-by-play |

**How the label is checked.** Agreement: class: Cohen's kappa of kind, defense position, double-team and fronted flag on re-shown items (at least 0.75); time: share of re-marked catch and seal frames within 2 frames (at least 0.9); identity: share of re-shown items with the same post player and defender (at least 1). Checks that send an item back: CC-03 (numbers on the roster), CC-08 (named-spot membership), CC-09 (event order), CC-11 (no duplicates), CC-12 (live main camera only).

## Chapter 28. Sets, alignments and systems (GS-TAC-10)

Order 28 of 33. Guide version draft-2. Tool: review tool. 269 work items, 2.76 h in all.

**What one label is.** One label is one MSU half-court chance with the name of what was run: the set family from the template list, or motion, continuity, isolation, scramble, or another named set written out; the alignment the five are in when the handler slows; and for a continuity or a rule-based offense the system and how many cycles it ran. A chance with a named set also gets its phase boundaries as frames. Chances against a zone or a press get their events tagged. He labels as a coach watching film would, with public coaching names. Combinations of screens (Spain, Ram, screen the screener) are not typed here when his atomic screen tags already give them: the tool derives them and shows a conflict if his family label disagrees.

**Rule and grammar references.** config/movement_grammar/composition.yaml; requirements R-ST-05, R-ST-07 and R-ST-37.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| set chances | 125 | 60 | one chance watched twice, three picks |
| phase boundaries | 104 | 8 | one stepped frame |
| zone and press chances | 40 | 40 | one chance with its events |

**Rules.**

1. Label as a coach watching film would, with public coaching names. Pick the set family from the list, or motion, continuity, isolation, scramble, or write out another named set.
2. Key the alignment the five are in when the handler slows.
3. For a named set mark the frame it starts (the entry pass or the first screen) and one frame per phase.
4. For a continuity or a rule-based offense pick the system and count the cycles it ran.
5. A combination of screens is not typed here when your own screen tags already give it.

**Edge cases.**

- You cannot choose between two families. Give both, first and second choice.
- The set breaks down after the first action. Label the set that was started; say broken in the note.
- A name comes up that is not in the list. Write it out; a name written five times joins the list.
- A call or a hand signal can be seen. Write it as free text; it is never matched to a set.

**Examples, in words.**

- Two bigs at the elbows, two shooters in the corners, the handler on top, then a ball screen from one elbow. Alignment horns, the set family of that name, start frame at the entry.

**Skip.**

- opponent sets
- transition chances: GS-TAC-09
- MSU's own play calls (see cannot_label_yet)
- replay footage; the hold game G04

**What the tool shows.** Shown to you: nobody. The session opens the chance, shows his own screen tags of it and the combinations they derive. Never shown: a set family, an alignment or a system from the session; the template the matcher scored highest.

**Not labelled yet.**

- MSU's call names. R-ST-05 asks agreement with coach labels; the only labeller is the owner and the names are public coaching names (R-ST-22 namespaces them). A set MSU calls by its own word is labelled by its public family or as other with a description.
- The broadcast phrase of a set (R-MD-31) is an audit of text, not a film label.
- Whether a departure from a set was a called counter or a broken play. He keys what happened; intent needs staff.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `chance` | id |  |  |
| `set_family` | enum | 16 values (`config/movement_grammar/composition.yaml`, templates) | the sixteen templates; the pick list is frozen after the first 40 chances |
| `offense_kind` | enum | continuity, motion, iso, scramble (`config/movement_grammar/composition.yaml`, items) | when no template fits |
| `other_named_set` | text |  | a public coaching name not in the list. A name that comes up five times is proposed for the list in the next guide version, and earlier chances keyed other are queued again |
| `second_choice` | code | a second family, or none | only when he cannot choose between two; the top-3 row counts either |
| `alignment` | code | horns, horns_stack, one_four_high, one_four_low, box, two_three_high, one_three_one, two_one_two, four_out_one_in, five_out, three_out_two_in, floppy | the codes of config/movement_grammar/composition.yaml alignments |
| `system_code` | text |  | continuity or rule-based system (R-ST-37), or none |
| `cycles` | int |  | completed cycles of the system |
| `t0_frame` | int (frame) |  | the frame the set starts: the entry pass or the first screen |
| `phase_boundary_frames` | list (frame) |  | one frame per phase start; R-ST-07 matches at 0.5 s |
| `set_call_seen` | text |  | a hand signal or a call he can see or hear; free text, never matched to staff vocabulary |
| `zone_press_event` | code | zone_screen, gap_drive_kick_out, saddle_dribble, trap_breaker_pass, press_reversal | chances against a zone or a press, with frame and players (R-ST-24) |

**How the label is checked.** Agreement: class: Cohen's kappa of set family, alignment and system on re-shown chances, with the confusion table; his family label against the combinations derived from his own screen tags (at least 0.75); time: share of re-marked phase frames within 2 frames; the test matches at 0.5 s (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- The sixteen templates as the pick list, frozen after the first 40 chances (question OQ-T6 of the tactics sets).

## Chapter 29. How a chance starts (advance, first pass, first action, matchups) (GS-TAC-11)

Order 29 of 33. Guide version draft-2. Tool: review tool. 258 work items, 2.70 h in all.

**What one label is.** One label is the start record of one chance, filled while he watches it once or twice: who brings the ball up and how, where and when it crosses half court, the first pass (passer, receiver, type), the first dribble after the first frontcourt catch (who, direction, hand, which way the defender forces him), the first action (type, side, frame), the sides the ball visits in order, how many passes and touches, and for a chance that ends in a shot how often the shooter's defender changed and why. On 43 chances he also taps the path of the ball through the court regions, and on 31 the five matchups at the start. Mismatches are marked where he sees one, and on the switches of GS-TAC-07 that leave one.

**Rule and grammar references.** config/named_spots.yaml (court regions); requirements R-PS-03 to R-PS-19, R-MX-02 and R-MX-04.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| chances shared with the chain pass | 60 | 55 | the start record without the pass fields |
| other chances | 55 | 75 | the whole start record |
| spot paths | 43 | 15 | about four taps |
| matchups at the start | 31 | 20 | five pairs |
| mismatches | 69 | 15 | cause, correction and two frames |

**Rules.**

1. Fill the start record while the chance is watched once or twice. Who brings the ball up and how, where and when it crosses half court, the first pass, the first dribble after the first frontcourt catch, the first action.
2. Then the sides the ball visits in order, and the counts of passes, touches and players who touch it.
3. A mismatch is keyed by the rule of this chapter, from the public roster. The two players are in position groups two apart, or their listed heights differ by 0.10 m or more.
4. Key the cause and the correction of a mismatch from the lists and mark its first and last frame.

**Edge cases.**

- The chance ends before the ball crosses half court. Only the advance fields are filled.
- A second chance after an offensive rebound has no advance.
- Whether a mismatch was hunted on purpose cannot be seen. Key how it arose (switch, cross-match, none).
- The first action is a screen you have tagged. The type is read from your tag and not keyed again.

**Examples, in words.**

- The point guard walks the ball up the right side, passes to the left wing, who dribbles left with his left hand into a ball screen. Advance dribble, crossing right, first pass a swing, first dribble left and left hand, first action ball screen on the left.

**Skip.**

- chances that end before the ball crosses half court: only the advance fields are filled
- second chances after an offensive rebound for the advance fields
- whether a mismatch was hunted on purpose when it cannot be seen: keyed switch or none
- replay footage; the hold game G04

**What the tool shows.** Shown to you: official record and his own earlier labels only: the play-by-play lineups as pick lists, the public roster for the mismatch rule, his pass tags of GS-TAC-04 for the first pass and the counts. Condition: nothing the session judges is shown; a class proposal opens only after a blind pilot of 30 chances at 0.90. Never shown: a first-action type or a pass type from the session; the matchups at the start: nearest-defender guesses would pull his label; a mismatch flag from the session.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `chance` | id |  |  |
| `offense_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `bring_up_player` | jersey number |  |  |
| `advance_mode` | code | dribble, pass, frontcourt_start |  |
| `crossing_side` | code | left, middle, right |  |
| `crossing_frame` | int (frame) |  | read from GS-STA-04 where the chance is one of its 188 crossings; marked here otherwise |
| `first_passer` | jersey number |  |  |
| `first_receiver` | jersey number |  |  |
| `first_pass_type` | code | wing_entry, slot, corner, post, high_post, reversal, skip, hand_off, ahead | the list of R-PS-04 |
| `first_dribbler` | jersey number |  |  |
| `first_dribble_direction` | code | middle, baseline_or_sideline |  |
| `first_dribble_side` | code | left, right |  |
| `becomes_drive` | bool |  |  |
| `first_dribble_hand` | code | left, right, not_visible | R-PS-19 |
| `forcing_direction` | code | left, right, none, not_visible | the way the on-ball defender's stance sends him |
| `first_action_type` | code | ball_screen, hand_off, post_touch, cut, drive, isolation, none | the list of R-PS-06 |
| `first_action_side` | code | left, middle, right |  |
| `first_action_frame` | int (frame) |  |  |
| `side_sequence` | list |  | left, middle, right in the order the ball visits them |
| `passes` | int |  |  |
| `touches` | int |  |  |
| `distinct_players` | int |  |  |
| `spot_path` | enum | backcourt, corner_three, wing_three, slot_three, top_three, long_mid_baseline, long_mid_wing, long_mid_top, short_mid, paint_non_ra, restricted_area (`config/named_spots.yaml`, entries) | the court regions the ball visits, in order, with the holder at each |
| `scheme_at_start` | code | read from the census row of GS-TAC-08 |  |
| `initial_matchups` | list |  | five pairs of jersey numbers, defender and attacker, at the chance start; none for a zone |
| `initiator_defender` | jersey number |  |  |
| `cross_match_at_start` | bool |  |  |
| `shooter_defender_changes` | int |  | chances that end in a shot |
| `change_reasons` | code | switch, help, rotation, cross_match, scramble |  |
| `mismatch` | bool |  | by the rule of the guide: the listed position groups of the two players are two apart (a guard on a center), or 0.10 m or more of listed height. Public roster data only |
| `mismatch_cause` | code | switch, transition_cross_match, scramble_after_offensive_rebound, help_rotation, zone_seam, substitution, hunted | the list of R-MX-02 |
| `mismatch_correction` | code | scram_switch, double_team, fronting, help_shading, timeout_or_substitution, none | the list of R-MX-04 |
| `mismatch_start_frame` | int (frame) |  |  |
| `mismatch_end_frame` | int (frame) |  |  |

**How the label is checked.** Agreement: class: Cohen's kappa of first-pass type, first-action type, dribble direction, mismatch cause and correction on re-shown chances (at least 0.75); identity: share of re-shown chances with the same players in every field (at least 1); count: share of re-shown chances with the same pass, touch and change counts (at least 0.9); time: share of re-marked crossing, first-action and mismatch frames within 2 frames (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-07 (legal transitions), CC-08 (named-spot membership), CC-09 (event order), CC-11 (no duplicates), CC-12 (live main camera only).

**For you to confirm.**

- The mismatch rule above (question OQ-T8 of the tactics sets).

## Chapter 30. Footwork, contests, rebounds and hustle (GS-TAC-05)

Order 30 of 33. Guide version draft-2. Tool: review tool. 594 work items, 3.09 h in all.

**What one label is.** Five small parts, each riding on items another set has already opened. Contest: on 125 of the shot items of GS-TAC-04, whether the closest defender has a hand up and the contest class. Rebounds: 106 missed shots with who boxes out whom and whether the rebound is contested, 62 of them with the point where the ball is secured. Deflections: every deflection and loose-ball recovery seen in the 144 chances of the chain pass. Assists: 150 made baskets of home games with the pass that led to them, by a video rule fixed before the first one is keyed. Footwork: 125 touches that start a dribble from a hold, stepped frame by frame for stop type, pivot foot, first step and a lifted pivot. Steals, blocks and charges as credited are the official record.

**Rule and grammar references.** config/movement_grammar/ball_actions.yaml; NCAA statisticians' manual (assists section); requirements R-EV-19, R-DQ-17, R-DT-21 and R-DT-22.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| contest keys | 125 | 5 | two keys on a shot item already open |
| rebound items | 106 | 15 | box-out pairs and the contested flag |
| landing points | 62 | 30 | a stepped frame, six landmarks and one point |
| deflection marks | 26 | 10 | player and a frame |
| assist audit | 150 | 12 | one made basket, one flag and one pick |
| footwork touches | 125 | 40 | stop type, pivot foot, first step with an arrow, lifted pivot |

**Rules.**

1. On a shot item key whether the closest defender has a hand above his shoulder toward the ball at the release, and the contest class.
2. On a missed shot pick who boxes out whom at the release and key whether the rebound is contested (an opponent within reach when it is secured).
3. On a made basket key whether the last pass led straight to the basket, by the video rule of this chapter, and pick the passer. The credited assist is hidden while you key.
4. On a footwork touch step frame by frame and key the stop type, the pivot foot, the first step and whether the pivot foot lifts before the ball leaves the hand.

**Edge cases.**

- The feet are hidden. Key not visible.
- A hop into a two-foot stop. Either foot may be the pivot until one lifts; the pivot is the foot that stays.
- A pass followed by two dribbles and a contested finish. Not an assist: the shooter made the shot himself. A pass that puts him behind the defense for a two-dribble layup nobody contests is an assist: the pass created the shot.
- A tip-out to a teammate is a deflection and a recovery, not a rebound for the tipper.

**Examples, in words.**

- A shooter rises with a defender one step away and no hand up. Hand up no, contest class open or late by the list.

**Skip.**

- hand-to-ball distance and release height: no 3-D truth on film
- steals, blocks and charges as credited: the official record
- venues other than the home arena for the stat-crew gap: fewer than three gold games each
- touches where the feet are hidden: keyed not_visible and counted
- replay footage; the hold game G04

**What the tool shows.** Shown to you: official record only: the play-by-play lists the missed shots, the made baskets with the credited assist hidden, and the players on the court as the pick list. Condition: nothing the session judges is shown; a class proposal opens only after a blind pilot of 30 items at 0.90. Never shown: the credited assist, block or steal beside the item (the row measures the gap to it); a foot, a frame or a contest class from the session.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | code | contest, rebound, deflection, loose_ball, assist, footwork |  |
| `hand_up` | bool |  | a hand of the closest defender above his shoulder toward the ball at release |
| `contest_class` | enum | block_attempt, late, none, smothered, soft, tight, unresolved (`config/vocab/actions_extra.yaml`, contest_classes.values) |  |
| `contested_rebound` | bool |  | an opponent within reach of the ball when it is secured |
| `box_out_pairs` | list |  | jersey numbers: who holds inside position on whom at the release (the box_out_position entry of config/named_spots.yaml) |
| `inside_count_offense` | int |  | attackers holding inside position at the release |
| `inside_count_defense` | int |  |  |
| `secured_frame` | int (frame) |  |  |
| `landing_point` | point (m) |  | the feet of the player who secures the ball, clicked with six landmarks of the same frame; floor metres by the mapping of GS-VIS-09 |
| `deflector` | jersey number |  |  |
| `deflection_frame` | int (frame) |  |  |
| `loose_ball_recoverer` | jersey number |  |  |
| `contact_kind` | enum | box_out_contact, charge_taken, floor_dive, post_contact, screen_absorbed, screen_set (`config/vocab/actions_extra.yaml`, contact_event_kinds.values) | charge taken and floor dive where he sees them; screen contact is a screen tag |
| `assist_by_video_rule` | bool |  | the last pass led straight to the basket, by the rule written in the guide before the part opens |
| `assist_passer` | jersey number |  |  |
| `stop_type` | enum | jump_stop, none, stride_stop (`config/vocab/actions_extra.yaml`, footwork.stop_type) |  |
| `pivot_foot` | code | left, right, none, not_visible |  |
| `first_step_kind` | enum | crossover_step, direct, drop_step, jab, none (`config/vocab/actions_extra.yaml`, footwork.first_step_kind) |  |
| `first_step_direction` | arrow (degrees) |  | an arrow on the floor plane from the player's feet; the test reads it against the player-to-rim line |
| `pivot_lifted_before_release` | bool |  | the pivot foot leaves the floor before the ball leaves the hand on the first dribble. A count of possible travels, never a violation |

**How the label is checked.** Agreement: class: Cohen's kappa of contest class, stop type, first-step kind and the three flags on re-shown items (at least 0.75); identity: share of re-shown items with the same box-out pairs, pivot foot and assist passer (at least 1); point: median distance between two clicks of one landing point, in metres on the floor (at most 0.1). Checks that send an item back: CC-03 (numbers on the roster), CC-08 (named-spot membership), CC-09 (event order), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- The video assist rule must be confirmed before the first basket is keyed (question OQ-T12 of the tactics sets, to-do TD-10). Proposed, as one rule - the pass created the shot: the shooter scores without having to beat a set defender after the catch. The number of dribbles is a help, not the rule. Draft 1 gave a dribble count here and another rule in the edge case above.

## Chapter 31. Rated decisions and doubled timing marks (GS-TAC-13)

Order 31 of 33. Guide version draft-2. Tool: review tool. 385 work items, 2.38 h in all.

**What one label is.** Four parts. (1) Rated decisions: on 135 touches he says whether the player had a clearly better option than the one he took, and which. The test reads only the sign. (2) Catch to action: the catch frame and the frame of the first action on 125 touches, marked a second time, blind, at least a week after the first marks of GS-VIS-08. (3) Reaction onsets: the same second mark for the 125 onset frames of GS-TAC-07, with a key for a defender who moved before the pass left the hand. The timing rows ask 80 to 100 ms, which is two to three frames; one mark is good to one frame, so the rows cannot be read until each time has two marks. (4) Fifty runs of a player between two court lines, with the two crossing frames: a known distance to check metres covered.

**Rule and grammar references.** decision K16; requirements R-VL-05, R-CO-01, R-CO-02, R-CO-03 and R-PL-23; config/named_spots.yaml (court lines).

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| rated decisions | 135 | 30 | one touch, one rating, one pick |
| catch and first-action marks | 125 | 16 | two stepped frames |
| onset marks | 125 | 20 | one stepped frame and one key |

**Rules.**

1. A rated decision asks one thing. Did the player have a clearly better option than the one he took, and which. Clearly better, not a little better.
2. Rate only touches on which all four teammates are in the picture.
3. A second mark is made blind, at least a week after the first. The first mark is hidden.
4. For a line crossing mark the first frame a foot is on or past each of the two painted lines.

**Edge cases.**

- Two options look equal. No better option.
- The better option needed a pass that no player could make. No better option.
- The defender moves toward the receiver before the pass leaves the hand. Key pre-moved.

**Examples, in words.**

- A driver draws two defenders and shoots over both while the corner shooter stands alone. Better option yes, the corner player.

**Skip.**

- touches with a teammate out of frame (decision rows)
- top speed, sprint counts and jump height: no film truth (core out_of_scope)
- the value in points of a decision: only its sign is rated
- replay footage; the hold game G04

**What the tool shows.** Shown to you: nobody. The first marks are hidden when he makes the second; the tool draws the items. Never shown: the first mark of any frame; the stored decision value or its sign; the stored latency.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | code | decision, catch_to_action, reaction_onset, line_crossing |  |
| `touch_ref` | id |  | a touch item of GS-VIS-08 |
| `option_taken` | code | pass, shot, drive, hold |  |
| `all_options_visible` | bool |  | the four teammates are in the frame; the row counts only such touches |
| `better_option` | code | none, pass_to_a_teammate, shot, drive | a clearly better option, not a marginal one; with the jersey number for a pass |
| `better_option_player` | jersey number |  |  |
| `catch_frame_second` | int (frame) |  | second blind mark |
| `first_action_frame_second` | int (frame) |  | second blind mark: the pass or shot release, or the first dribble leaving the hand |
| `first_action_kind` | code | pass, shot, dribble |  |
| `onset_frame_second` | int (frame) |  | second blind mark of the closer's first movement |
| `pre_moved` | bool |  | the defender moves toward the receiver before the release frame (R-CO-03) |
| `runner` | jersey number |  |  |
| `line_a` | code | baseline, free_throw_line, three_point_arc_top, division_line | painted lines of config/named_spots.yaml; the distance between two lines comes from its constants |
| `line_b` | code | as line_a, at the other end where needed |  |
| `cross_a_frame` | int (frame) |  | first frame a foot is on or past the line |
| `cross_b_frame` | int (frame) |  |  |

**How the label is checked.** Agreement: time: share of first and second marks of one frame within 2 frames, per frame type (catch, first action, onset, crossing) (at least 0.9); class: Cohen's kappa of the better-option rating on 60 re-shown touches; owner against the session beside it (at least 0.75). Checks that send an item back: CC-03 (numbers on the roster), CC-09 (event order), CC-12 (live main camera only).

**For you to confirm.**

- Every timing frame is marked twice (question OQ-T9 of the tactics sets).

## Chapter 32. Coach reactions, conduct gestures, bench counts (GS-TAC-14)

Order 32 of 33. Guide version draft-2. Tool: review tool. 265 work items, 0.98 h in all.

**What one label is.** Three kinds of clip. A coach clip is a few seconds in which the broadcast shows a head coach; he keys what the coach does (seated, standing, gesturing, talking to an official). A conduct clip is a dead-ball window after a whistle or a basket; he keys the gesture of a player if there is one (complaint to an official, standing over an opponent, pointing, calling to the crowd, celebration), who makes it and at whom. A bench still is one wide view of a bench; he counts the people by role. The coach is known by where he stands and the player by his number; no face is used, stored or matched.

**Rule and grammar references.** requirements R-CC-04, R-CC-10 and R-CC-11; owner decision OD-GL-5.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| coach clips | 125 | 10 | one key on a 4 s clip |
| conduct clips | 125 | 12 | one key, sometimes a pick and a frame |
| technical fouls | 3 | 20 | one link |
| bench counts | 12 | 60 | one still found and counted by role |

**Rules.**

1. On a coach clip key what the head coach does (seated, standing, gesturing, talking to an official). He is known by where he stands, never by his face.
2. On a conduct clip key the gesture of a player if there is one, who makes it and at whom.
3. On a bench still count the people by role.

**Edge cases.**

- Two coaches stand. The head coach is the one in the coaching box nearest the scorer's table, or as the broadcast caption names him.
- A celebration with teammates is a gesture of the class celebration, not conduct toward an opponent.
- What a coach says, and what a timeout is for, is not labelled.

**Examples, in words.**

- After a whistle a player spreads his arms toward the nearest official. Gesture complaint to an official, the player by number, target official.

**Skip.**

- any face crop, face keypoint or face match: never made, never stored
- what a coach says and what a timeout is for: staff vocabulary (core out_of_scope R-CC-07)
- gestures of bench players and staff toward officials beyond the head coach clip
- spectators
- the hold game G04

**What the tool shows.** Shown to you: official record and his own earlier labels only: the play-by-play technical fouls, the camera-view keys of GS-VIS-11 and the dead-ball windows of GS-STA-05 as the lists. Condition: a class proposal opens only after a blind pilot of 30 clips at 0.90. Never shown: a reaction or gesture class from the session; any identification of a person by the face.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `item_kind` | code | coach_clip, conduct_clip, technical_foul, bench_still |  |
| `camera_view` | enum | bench, main_high_side, handheld_iso (`config/vocab/actions_extra.yaml`, camera_views.values) |  |
| `coach_team` | enum | home, away (`config/state_machine.yaml`, dimensions.team_control.values) |  |
| `coach_reaction` | code | seated, standing, gesturing, talking_to_official, other, not_visible | R-CC-04 |
| `gesture` | enum | bench_gesture, celebration, complaint_to_official, crowd_incite, point_at_opponent, taunt_stand_over (`config/vocab/actions_extra.yaml`, gestures.conduct) | or none |
| `gesture_player` | jersey number |  |  |
| `gesture_target` | code | official, opponent, crowd, teammate, none |  |
| `gesture_frame` | int (frame) |  |  |
| `technical_linked` | code | gesture_seen, not_visible | for every technical foul on a player in the play-by-play |
| `role_counts` | enum | assistant_coach, athletic_trainer, head_coach, manager, operations_staff, other, strength_coach, team_physician, uniformed_non_playing_player, unknown, video_staff (`config/vocab/actions_extra.yaml`, bench_roles.values) | one count per role |
| `count_basis` | code | wide_view_at_timeout, pregame, other |  |

**How the label is checked.** Agreement: class: Cohen's kappa of the coach reaction and of the gesture on re-shown clips, with raw agreement (at least 0.75); count: share of re-counted benches with every role count within 1 (at least 0.9). Checks that send an item back: CC-03 (numbers on the roster), CC-10 (official counts), CC-12 (live main camera only).

**For you to confirm.**

- This set is the first to be cut if hours run short (question OQ-T11 of the tactics sets).

## Chapter 33. Appearance card items (GS-VIS-06)

Order 33 of 33. Guide version draft-2. Tool: review tool. 50 work items, 0.21 h in all.

**What one label is.** One clothing item of one player in one game, as the appearance card stores it: shoe colour, headband, tights. The row still asks for protective equipment. The identity pack dropped that on the owner's word (health-adjacent, not an identity cue), and this pack labels no health cue. So the set covers the three clothing fields only, and it is the first candidate to be cut.

**Rule and grammar references.** config/identity_pack.yaml (appearance cue); requirement R-ID-16; owner decision OD-GL-5.

**What you do.**

| Step | Items | About (s) | What |
|---|---|---|---|
| player-games | 50 | 15 | three keys on one still per player-game |

**Rules.**

1. On one clear main-camera still of the player key the shoe colour, whether he wears a headband and whether he wears tights.
2. No protective equipment of any kind is labelled (tape, braces, wraps, sleeves, masks, goggles).
3. Key only what the still shows. If no clear still of the player exists in that game, key unresolved.

**Edge cases.**

- Shoes of two colours. The main colour of the upper.
- He changes shoes at half-time. Two items with their stills.

**Examples, in words.**

- White shoes, no headband, black tights. Three keys.

**Skip.**

- protective equipment of any kind (tape, braces, wraps, sleeves, masks, goggles): never labelled
- arm sleeves, until the open question of the identity pack is answered
- the hold game G04

**What the tool shows.** Shown to you: session: picks a clear main-camera still of the player; no value is filled in. Condition: no value is pre-filled; a value guess opens only after a blind pilot of at least 30 items at 0.90. Never shown: any health-adjacent item.

**Fields.**

| Field | Type | Values | Note |
|---|---|---|---|
| `player` | roster slot |  | names stay private; no face crop (OD-GL-5) |
| `item` | class | shoe_colour, headband, tights |  |
| `value` | text |  | a colour name for shoes; yes or no for headband and tights; unresolved when it cannot be seen |
| `sighting_frame` | int (frame) |  | the main-camera still the value was read from |

**How the label is checked.** Agreement: class: Cohen's kappa per item between the first label and the blind re-show (at least 0.75). Checks that send an item back: CC-03 (numbers on the roster).

**For you to confirm.**

- Drop the row and this set (question OQ-V4 of the vision sets).
