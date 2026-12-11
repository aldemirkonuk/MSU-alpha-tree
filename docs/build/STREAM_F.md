# Stream F: the game reasoning engine (version 0)

Version 0, 4 Dec 2026. Read `docs/build/MISSION.md` first. One component holds what is certain or countable at
every instant of a game and hands it to the vision layers as constraints and anchors. Code `src/msu_alpha/reason/`,
68 tests in `tests/reason/`, tool `tools/reason/acceptance.py`, numbers `results/reason/acceptance.json`.

## 1. What the engine guarantees

- **No output for a bad game.** A game that fails the game-quality gate of `config/data_platform.yaml` (ALG-TN-4)
  raises `GateFailed`. Nothing is guessed for it.
- **Three answers, never a silent guess.** `certain` (exactly these five), `candidates` (the five are among
  `players` and `candidates`), `unknown` (the rows cannot bound the five; `players` lists who the rows have on).
  An answer that is not certain says why, and every answer names the play rows it rests on.
- **The same ten between two stops.** The game clock is cut into live windows. A window ends at every stop the rows
  imply: foul, violation, ball out of bounds after a try, timeout, challenge, free throw, period end, and a
  substitution row itself. A made field goal is not a stop. Inside a window no row lets anyone enter or leave.
- **Line-ups from single rows, not from a running list.** Each player has facts: `in`, `out` (substitution rows)
  and `on` (he shot, rebounded, assisted, stole, blocked, lost the ball, fouled, shot a free throw, jumped at the
  tip). Where a player's own facts agree he is on or off. Where they disagree (in ... in, out ... out, an act while
  the rows have him on the bench) he is `open` over that stretch and the team's answer is `candidates`.
- **Doubt where the feed is known to be weak.** (1) An act within 3 s of the player's own substitution on the wrong
  side of it, or a free throw, foul or violation by a player whose row brings him on at that very stop: the windows
  between are `candidates` (the rows may be one stop late). (2) A period that starts without a substitution row of a
  team: a player carried over is certain only if his own next row of that period has him on. (3) Fewer than five
  named at the tip: candidates from the provider's on-floor list. (4) More than five on by the rows: all of them
  are candidates except those who act in that window. The provider's on-floor list decides nothing else.
- **Countable state from the project's fold.** Score, period, team and personal fouls, timeouts left, possession,
  arrow, bonus and who has fouled out come from the production fold (`msu_alpha.state.fold_game`, called in one
  place, `reason/statefold.py`), each value with the transition type, rule name and row that set it. No second
  state machine exists here. Graded `inferred` where the walk inferred possession, `doubt` after a possession
  break of the walk, and `doubt` for team fouls and bonus after a technical foul (its class is not in the feed).
- **Row order does not matter.** The source orders the rows of one clock reading differently on every call:
  line-ups, windows, state at every row and anchors are equal for any order (tested by shuffling inside a second).

## 2. The API (plain Python; needs pyyaml only)

```python
from msu_alpha.reason import discover, load_game          # discover(): every held game, as codes P01...
e = load_game(game)                                       # or GameEngine(record, plays); raises GateFailed
e.on_court(team, t)            # Lineup: status, players, candidates, closed, reasons, rows
e.same_ten_window(t)           # SameTen: window, clock span, status, both line-ups, the two stops, core, stint
e.dead_balls(t0, t1)           # the stops: clock, causes, logged_whistle, players entering, rows
e.state(t)                     # State: values, changed_by (ttype, rule, row), certainty per field, changing
e.anchors(t0, t1, kinds=, team=, player=, strength=)      # Anchor: who, what, when (t_lo, t_hi), where, strength
e.unaccounted(seen_locked, t)  # per team: must_be_on, may_be_on, free_places, entering_track_can_be, impossible
e.reachable(xy, dt, speed_mps=None)                       # Reach: radius, bounds, sources; .contains(xy)
e.contradictions(observations) # not_on_court, six_on_court, two_places, too_fast, wrong_team, disqualified ...
```

`t` is `(period, seconds left)` or elapsed game-clock seconds; or pass `event=i`, a row index of `e.rows`. A team is
`"home"`, `"away"` or a team id of the record. During a stop the clock stands still while free throws and
substitutions happen: a clock reading cannot tell before from after, so within 3 s of a stop at which a team
changes `on_court` returns the union as `candidates`; `event=i` is exact.

Anchors. `strong`: the place is known (a try with a feed location, a free throw at the line of the attacked basket,
the tip, a block near the blocked try). `medium`: on the court at a known moment, place unknown. `weak`:
substitution rows and technical fouls. Places come in two frames (`reason/court.py`): the court frame in metres, and
the rim frame of `geometry.py`. A team's attacked end per period is read from where its tries lie.

Parameters with sources (`reason/params.py`, printed into the results file): top speed 10 m/s and acceleration
12 m/s2 (`config/invariants.yaml`, R-IV-13, proposals); reach = 10 m/s x dt, less when the last speed is known;
clock tolerance of a substitution row 3 s (three times the measured keying error, 1.05 s); a made field goal lies
between 3.6 s before and 6.5 s after the moment the clock shows the row's reading (95 %; `results/live_state_test/
measured_sensors.json`, `results/w3_intake/made_basket_lag.md`); the same span is assumed for other acts.

## 3. Acceptance numbers (the 99 % tier)

Run of 4 Dec 2026, code `cafaac9920905449`, `holdout_touched` true, 8,063 games held. **Development** = the 23
development games of the register plus the 8,026 games it does not hold yet: 8,049, of which 7,935 pass the gate
(failed: 61 attribution, 19 coverage, 17 score, 17 too many gaps). **Held out** = 13, all pass. Intervals are 95 %
with games as the unit (10,000 resamples of games; exact for a share of games); with no failing game the lower end
is 0.025^(1/n). A number of the tier is accepted when its lower end is at or above 0.99.

| Number | Development | Held out |
|---|---|---|
| (a) minutes per player less than 1 min from the box, team-games all certain | 0.9916 [0.9893, 0.9938], 485 games: not accepted | 0.9936 [0.9803, 1], 11 games: not accepted |
| (a) the same within 0.5 min, within 1.5 min; largest difference | 0.9227, 0.9991; 1.92 min | 0.9427, 1.0000; 1.38 min |
| (a) the five at the tip equal the box starters (team-games) | 743 of 743, lower end 0.9950: meets | 19 of 19, lower end 0.8235: not accepted |
| (a) share of game time certain (coverage, no bar) | 0.9856 [0.9843, 0.9869]; candidates 0.0128, unknown 0.0016 | 0.9965 [0.9917, 1] |
| (b) player points, fouls, rebounds, turnovers equal the box | 0.9995, 0.9987, 0.9987, 0.9992; lower ends 0.9986, 0.9977, 0.9972, 0.9981; 542 games: meet | 1, 1, 0.9901, 1; lower ends 0.753, 0.753, 0.970, 0.753; 13 games: not accepted |
| (b) team points, fouls, rebounds, turnovers equal the box | 0.9982, 0.9816, 0.9908, 0.9926; lower ends 0.9954, 0.9724, 0.9835, 0.9862; 544 games: points meets | 1, 1, 1, 1; lower end 0.753: not accepted |
| (b) score at every clock reading equals the rows' running score | 0.99997 [0.99995, 0.99999], 7,935 games: meets | 1, 13 games, lower end 0.753: not accepted |
| (c) share of game time with the same ten known (coverage) | 0.9724 [0.9699, 0.9748]; 0.8932 farther than 3 s from a substitution stop | 0.9930 [0.9833, 1]; 0.9021 |
| (c) length of a known window in s: p10, p50, p90, p99, max | 5, 29, 86, 166, 543; 61.9 windows a game | 8, 30, 89, 171, 217; 58.5 |
| (d) anchors a game; with a place; with a feed location | 464.2 [463.1, 465.4]; 152.6; 107.2 (0.909 of tries) | 480.2 [458.6, 497.4]; 150.1; 105.9 |
| (e) games with a line-up break; their team time not certain | 2,504 of 7,935, 0.3156 [0.3053, 0.3259]; 0.046 | 4 of 13, 0.31 [0.09, 0.61]; 0.011 |
| (e) box minutes inside the engine's interval, team-games with a break | 975 of 981 player-games, 99 team-games | 44 of 45, 4 team-games |
| (e) certain time a minute or more above the box | 40 of 7,447 player-games, in 38 of 542 games | 2 of 202, in 2 of 13 games |

Read with it. Nothing is accepted on 13 held-out games, whatever the value (open point 1). Fouls have no running
count in the feed: they are checked against the box only. Score at every single row is 0.9963 (the rows of one
reading come in any order). Assists equal the box for 0.96 of players and 0.70 of teams: the feed does not credit
them all. Anchors a game: tries 118.0, rebounds 63.6, free throws 40.6, fouls 34.7, assists 27.4, turnovers 22.8,
steals 13.7, blocks 6.7, substitution rows 134.6; strong 152.6, medium 176.8, weak 134.9; 683 development games
have no feed location. Why a team is not certain, in team-seconds of development games: more than five on by the
rows 37 %, a player's rows contradict 32 %, an act on the wrong side of his own substitution 15 %, fewer than five
named 10 %, a period start without rows 5 %, the tip 1 %.

## 4. What it cannot know

- A stop without a row and without a substitution (ball out of bounds with possession kept, held ball, injury).
  A window is the longest stretch the feed allows; a clock that stands still inside one is a stop the feed missed.
- A substitution keyed late, or not at all, when the player who came on does nothing countable before his row and
  nobody's later row contradicts it. The engine then says certain and is wrong. The box bounds how often (section 3).
- Where anybody stands, except at an anchor with a place; which end of the arena is "low" in the feed's frame;
  video time (the scorebug reader maps a frame to a clock reading); what the feed does not credit; jersey numbers.
- The game as it happens. Version 0 reads the whole game: later rows confirm or open earlier windows. A live mode
  must grade a window from the rows so far and is not built.

## 5. How the vision layers call it

1. Once per game: `e = load_game(game)`. On `GateFailed` run without constraints and say so in the run record.
2. Live play, clock reading `t` from the scorebug: `ten = e.same_ten_window(t)`. For the whole window the labels
   of a team are restricted to `ten.home.players` (plus `candidates` when not certain). Use `ten.core` to know when
   a frame is safely away from both stops. `ten.stint` is the longer stretch with the same ten by the rows.
3. A track enters the frame: `e.unaccounted(locked, t)[side].entering_track_can_be`, and for each of those players
   `e.reachable(last_xy, dt).contains(new_xy)`. The line-up stays a prior and a veto, never a creator; elimination
   alone never locks (identity pack 0.2.0, P07 and SM-2).
4. Clock stopped at a reading: `e.dead_balls(t, t)` gives the cause and how many players enter. Release the labels
   of the team that changes (SM-9); a stop with five entering is the mass-substitution case (E29).
5. Anchors: `e.anchors(t0, t1, strength="strong")` gives who must be at which place in which span. The tracked
   shooter must land on the feed location (milestone M1); free-throw shooters and the tip are further checks.
6. After labelling: `e.contradictions(observations)`; each one is an alarm row for the switch log.

## 6. Not done, and open points

Not done in version 0: a live mode, and the map from a frame to a clock reading (stream B owns it); splitting a
window at a stop the scorebug shows and the feed lacks (the engine takes no video signal yet); engine output in the
lake with run records (slice E2); jersey numbers on the players (stream G); an independent check on another model,
as the operating rules ask (only the builder's own tests ran). Also open: the 3.76 stops a game known only from
substitution rows are whistles the feed did not log, or rows keyed late. Video decides. If late, the window before
each should be `candidates` (about 6 % of game time).

Open points for the owner, each with the working answer:

1. **Held-out games.** The register holds 13 held-out games; 8,026 held games are not assigned and count as
   development here. Nothing of the tier can be accepted on 13 games (no failure in n games gives a lower end of
   0.025^(1/n): 0.753 at 13; 368 are needed). Recommended: stream E assigns the new games by its rule and stream F
   takes its held-out evidence from games P569 and later only. P38 to P568 were open while these rules were written.
2. **"Within the box's rounding".** The box gives whole minutes that add up to the team total, so one player
   often carries the remainder. Recommended: within rounding means less than one minute; 0.5 and 1.5 are printed
   beside it. In 20 of the 34 development team-games with a difference of a minute or more, no other player is
   half a minute off the other way: the remainder pattern, not a wrong line-up.
3. **Coverage against safety.** The doubt rule of section 1 costs about 0.3 points of same-ten time (197
   development games) and closes the late-row case the fault tests found. Recommended: keep it.
4. **Technical fouls.** The feed does not give their class, the fold counts each as a team foul, and the team box
   disagrees in about 2 % of team-games. The engine grades team fouls and bonus `doubt` after one. Recommended:
   keep until the scorebug foul count is read; then the state machine gets the class (pack first).
5. **More box scores.** Player boxes are held for Big Ten team-games only. Recommended: none needed once the split
   is extended.
