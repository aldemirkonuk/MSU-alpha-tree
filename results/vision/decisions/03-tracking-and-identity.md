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
