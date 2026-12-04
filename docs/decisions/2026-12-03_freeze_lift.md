# Freeze lifted: the 18 blocking items and what was decided (3 Dec 2026)

Aldemir, 3 Dec 2026, in chat: "okay, freeze lifted". He also wrote: "You decide the 18 items that block lifting the
freeze" and asked to see them in one place. This page is that place.

How to read it: **Decided** means Claude decided it under that delegation, following the recommendation the inventory
already carried. Say "change N" to overrule any row. **Yours** means only you can do it (your accounts, your time, or a
choice about what becomes public).

## The 18 items

| # | Item | Status | Decision |
|---|---|---|---|
| 1 | Sign-off of the requirements | Decided | Revision 759 of the live document is the signed baseline. Everything still open is listed below and in the pack pages; nothing is hidden by the sign-off. |
| 2 | Two texts said how the freeze is lifted | Decided | `coord/PROTOCOL.md` now says the freeze was lifted on 3 Dec 2026 and keeps the old exceptions as history. |
| 3 | 76 rows marked "pending sign-off" | Decided | The marker is removed with the next requirements batch; item 1 is the sign-off they waited for. |
| 4 | Publish the requirements in the public repo? | Decided by you, 3 Dec: **yes** | A scrubbed copy (ids and text, no private paths) replaces the old export in `docs/requirements.md` after the next requirements batch. |
| 5 | Scope of the sign-off | Decided | The main tab is signed. The other tabs (validation of 20 Oct, hypothesis candidates, stat catalogue, improvement pass) are reference, not signed. |
| 6 | Exceptions given in chat but never written down | Decided | Written into `coord/PROTOCOL.md` as dated history: B1G+ downloads (23 Oct), live delay measurement (11 Nov), Claude labelling (11 Nov). |
| 7 | Your "done" on each baseline | Decided | Each baseline is accepted as "version X, open items listed", not as finished. Table below. |
| 8 | Paused task 002 (team clustering) | Decided | Cancelled. It predates the identity pack. The build tasks come from `docs/build/MISSION.md`. |
| 9 | Code written during the freeze: delete or keep | Decided | Three classes: evidence only (deleted once production reproduces it), reference oracle (kept under `tools/`, never imported by `src/`), seed (moved into `src/` with its tests). The list is made per tool as each part is built. |
| 10 | Five proposed schema change sets | Decided | Approved, applied in this order as the build reaches them: named spots, platform, live state, views, the 18 Oct column set. One commit each, with tests. |
| 11 | Rotate the CBBD and Parse keys (D45) | Decided by you, 3 Dec: **later** | Still to do by you. They appeared in chat in plain text. Until the new CBBD key is in your environment as `CBBD_API_KEY`, the market collector runs on sources that need no key. |
| 12 | K09 state harness: "remove before production" | Decided | It is removed when the production state fold reproduces its results on the 37 games, not at the first commit. |
| 13 | Foul trouble in the last 300 s of the first half | Decided | 3 fouls. |
| 14 | What a live run writes as "pass" | Decided | Three values stay: live with the feed writes `anchored`, live without writes `blind`; `run_records.mode` tells live from post-game runs. |
| 15 | Rule for re-scoring after a play-by-play correction | Decided | Rows that differ from a full rebuild are rewritten; stats are re-run by their declared inputs. The clock-overlap rule is dropped. |
| 16 | Tables in the first build | Decided | The nine tables a priority requirement cannot work without join the first build list. |
| 17 | Data platform accepted with failed acceptance rows | Decided | Accepted with four rows openly failed; each has an owner question and stays visible. |
| 18 | Foul-trouble flag on the half-time packet | Decided | The cut-off of the first second of the second half, with the plain 2- and 4-foul counts beside it. |

## Baselines as accepted

| Baseline | Version | Accepted as |
|---|---|---|
| 1 Named spots | 0.3.4 | Reviewed twice, audit closed |
| 2 Movement grammar | family versions of 2 Dec | Audit closed; composition reports two modes |
| 3 Identity | 0.2.0 | Zero swaps on eight seeds in simulation; 0.3.0 (unique lock, edge cases) in progress |
| 4 Live game state | 0.1.1 | Review loop closed |
| 5 Views catalogue | 0.1.0 | Review found 36 defects; fixes in progress |
| 6 Data platform | 0.1.1 | Review loop closed; 4 acceptance rows failed and stated |
| 7 Labelling plan | 0.1.0 | Not reviewed yet |
| 8 Freeze-exit checklist | in progress | Becomes the list of open items carried into the build |

## "Yes to recommended" per pack

Each pack lists its open questions with a recommended answer. Aldemir, 3 Dec 2026: "yes to all recommended". The
recommended answers are therefore the answers; each pack records them as decided on 3 Dec as it is next touched. The
same yes covers the 66 requirement edits the upkeep runs proposed (CH-240 to CH-307). Counts on 3 Dec: live state 29, data platform 32, labelling plan 44, views 40, identity 22,
movement 14.

Four that still need something from you, because a yes cannot do them:

1. Labelling budget: how many hours a week you will label. The plan is cut to fit that number.
2. Confirm the 56 turnover labels in "gold v0" that Claude decided and you never saw (about 40 minutes).
3. Recordings of two or three games this season at 1080p and 59.94 fps, for the later identity gold set (the first one is built on the 720p pool and says so).
4. The new CBBD key (item 11).

## Still only yours

- The CBBD key you supplied on 4 Dec was typed into chat in plain text, like the one before it. It works and is stored in the keychain; rotate it once more when convenient and add the new one to the keychain yourself (`security add-generic-password -a msu-alpha -s CBBD_API_KEY -w` then paste when asked), so it never appears in a chat. The Parse key is still to be dropped.
- Record two or three games this season at 1080p and 59.94 fps.
- Your weekly labelling hours, and the 56 "gold v0" confirmations.
- Any paid data source (for example a paid odds history): nothing is bought without your written yes.

## Market sources (decided 3 and 4 Dec 2026)

| Source | Decision | Why |
|---|---|---|
| ESPN odds feed | **Off** (corrected 4 Dec) | The lead first wrote "on". That was wrong: decision D39 of 19 Oct is "No ESPN in the collector", because ESPN's terms bar automated collection. The source is written and tested on synthetic data only, and stays off unless Aldemir reverses D39 himself. Consequence: no in-play game clock and score from a market source; schedules and closing lines come from CBBD. |
| CBBD play-by-play and betting lines | **On** (4 Dec) | Aldemir supplied a new key on 4 Dec. It is kept in the macOS keychain, never in a file or the repo. Shared monthly call budget: about 450 calls for more games, 60 for betting lines, the rest in reserve. |
| Paid odds history | Off | Aldemir, 4 Dec: "no budget" |
| Kalshi | **On, public market data only** (4 Dec) | Aldemir received written permission from Kalshi for academic, educational and non-commercial research on publicly displayed data, and pasted it into the lead session; a record is kept in the private folder and he holds the original. Limits: no account login or key, no trading, raw data stays private, low request rate. Without that letter Kalshi's Developer Agreement (v1.1, sections 3, 3.1, 3.5) would forbid this use. |
| Polymarket | **On, public market data only** (4 Dec) | Aldemir states he holds the same written permission from Polymarket; he is to save that message in the private folder. Same limits; wallet addresses are never stored. |
