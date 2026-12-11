"""Who is on the court: five per team in every live window, with an explicit certainty.

Inputs are facts read from single rows, never a running line-up:

  in    a substitution row "subbing in":  the player is off before that stop and on after it
  out   a substitution row "subbing out": on before, off after
  on    the player did something only a player on the court can do (a try, a rebound, an assist, a steal, a
        block, a turnover, a personal foul, a free throw, the opening tip): on in that window

Between two facts of one player that agree (on after the first and on before the second, or off and off) the
player holds that state. Where they disagree a row is missing, late or names the wrong player (in ... in,
out ... out, an act while the rows say he sits): the player is `open` over that stretch. Each window is then
counted per team:

  certain     exactly five players are on by their own facts and no player of the team is open
  candidates  the five are among `players` (on by the rows) and `candidates` (the open players, or all those the
              rows put on when they put on more than five)
  unknown     the rows cannot name five even with every candidate; `players` still lists who is on by the rows

Clock error of the feed. A substitution row carries the clock reading the scorer keyed, and so does an act. An act
within `tolerance_s` of the player's own substitution, on the wrong side of it, does not open the player's whole
stretch: it is the error of two clock readings, or rows keyed one stop late. It is dropped as a fact (counted in
`jitter`), and the windows between the act and that stop are put in doubt: there the team's answer is "candidates",
the union of the line-up before the stop and after it. The same holds for a free throw, a foul or a violation by a
player whose own row brings him on at that very stop: he was fouled, or fouled, before he came on by the rows.
The engine also answers "candidates" for a clock reading that close to a substitution stop (engine.on_court).

The on-floor list the source attaches to each row is not used to decide anything: it is the provider's running
line-up, made from the same substitution rows. It is read only where the rows name fewer than five players at the
tip, as a list of candidates.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from msu_alpha.reason.windows import FG_TYPES, REBOUND_TYPES

SIDES = ("home", "away")
ON, OFF, OPEN = "on", "off", "open"
CERTAIN, CANDIDATES, UNKNOWN = "certain", "candidates", "unknown"
FIVE = 5
# rows of live play that name players who must be on the court
LIVE_ACT_TYPES = FG_TYPES | {"Block Shot", "Steal", "Lost Ball Turnover"} | set(REBOUND_TYPES)
# rows at a stop whose player was on the court in the window that the stop ended
STOP_ACT_TYPES = ("PersonalFoul", "MadeFreeThrow", "Lost Ball Turnover")


def other(side: str) -> str:
    return {"home": "away", "away": "home"}[side]


@dataclass(frozen=True)
class Fact:
    pos: int            # 2k = stop k, 2k + 1 = window k
    kind: str           # in, out, on
    row: int            # index of the row it was read from
    pre: bool           # on before the fact
    post: bool          # on after it


@dataclass
class Lineup:
    """The answer for one team in one window (or, from the engine, at one clock reading)."""
    side: str
    window: int
    status: str                                    # certain, candidates, unknown
    players: tuple = ()                            # on by the rows (the five when certain)
    candidates: tuple = ()                         # may be on instead of, or besides, `players` (empty when certain)
    closed: bool = True                            # False: a player outside players + candidates may be on
    reasons: tuple = ()                            # why it is not certain
    rows: tuple = field(default=(), repr=False)    # rows the answer rests on (indexes into the fold's rows)

    @property
    def certain(self) -> bool:
        return self.status == CERTAIN

    @property
    def possible(self) -> frozenset:
        return frozenset(self.players) | frozenset(self.candidates)


def player_sides(rows: list) -> dict:
    """player id -> side, from rows that carry a side. A player seen on both sides is left out."""
    seen = defaultdict(set)
    for r in rows:
        if r["side"] in SIDES:
            for p in r["participants"]:
                if "id" in p:
                    seen[str(p["id"])].add(r["side"])
        for p in r["floor"]:
            seen[str(p["id"])].add(p["side"])
    return {p: next(iter(s)) for p, s in seen.items() if len(s) == 1}


@dataclass
class Facts:
    by_side: dict                                  # side -> {player: [Fact] in game order}
    jitter: list = field(default_factory=list)     # rows of acts dropped as clock error of the feed
    both_sides: tuple = ()                         # players the rows put on both teams (left out)
    doubts: list = field(default_factory=list)     # (side, window, stop, row): the stop's rows may belong elsewhere


def read_facts(rows: list, place: list, dead: list, tolerance_s: float = 3.0, half_s: int = 1200,
               extra_s: int = 300) -> Facts:
    """Rows -> the facts of every player. `place` and `dead` come from windows.build."""
    from msu_alpha.reason.windows import elapsed_s
    sides = player_sides(rows)
    subs = defaultdict(list)                       # (stop, player, side) -> [(row, kind)]
    acts = []                                      # (window, row, player, side, elapsed of the act)
    for i, r in enumerate(rows):
        where, k = place[i]
        pt = r["ptype"]
        ids = [str(p["id"]) for p in r["participants"] if "id" in p]
        if not ids:
            continue
        e = elapsed_s(r["period"], r["clock_s"], half_s, extra_s)
        if pt == "Substitution":
            if r["side"] in SIDES and where == "stop":
                kind = "in" if "subbing in" in r["text"] else "out" if "subbing out" in r["text"] else None
                if kind:
                    subs[(k, ids[0], r["side"])].append((i, kind))
        elif pt == "Jumpball":
            for p in ids:                          # the opening tip: on in the first window
                if sides.get(p) in SIDES and r["period"] == 1:
                    acts.append((0, i, p, sides[p], 0.0))
        elif r["side"] not in SIDES:
            continue
        elif where == "window" and pt in LIVE_ACT_TYPES:
            for p in ids:
                acts.append((k, i, p, r["side"], e))
        elif where == "stop" and pt in STOP_ACT_TYPES and k > 0:
            acts.append((k - 1, i, ids[0], r["side"], e))     # he was on in the window this stop ended
    out = {s: defaultdict(list) for s in SIDES}
    ins, outs = defaultdict(list), defaultdict(list)          # player -> stops of his in rows, of his out rows
    for (k, p, side), lst in sorted(subs.items()):
        kinds = [kind for _, kind in lst]
        n_in, n_out = kinds.count("in"), kinds.count("out")
        row = lst[0][0]
        if n_in > n_out:
            out[side][p].append(Fact(2 * k, "in", row, False, True))
            ins[p].append(k)
        elif n_out > n_in:
            out[side][p].append(Fact(2 * k, "out", row, True, False))
            outs[p].append(k)
        elif kinds[0] == "out" and k > 0:          # out and back in at one stop: on before and after
            out[side][p].append(Fact(2 * k - 1, "on", row, True, True))
        # in and out again at one stop: no fact
    jitter, doubts = [], []
    n_windows = len(dead) - 1
    for w, i, p, side, e in acts:
        next_in = next((k for k in ins[p] if k > w), None)
        last_out = next((k for k in reversed(outs[p]) if k <= w), None)
        at_stop = place[i][0] == "stop" and rows[i]["ptype"] != "Jumpball"
        if next_in is not None and (dead[next_in].elapsed_s - e <= tolerance_s
                                    or (at_stop and next_in == place[i][1])):
            jitter.append(i)                       # the act may lie after his entry, or his row is late
            doubts += [(side, x, next_in, i) for x in range(w, min(next_in, n_windows))]
            continue
        if last_out is not None and e - dead[last_out].elapsed_s <= tolerance_s:
            jitter.append(i)                       # the act may lie before his exit, or the stop is keyed early
            doubts += [(side, x, last_out, i) for x in range(last_out, min(w + 1, n_windows))]
            continue
        out[side][p].append(Fact(2 * w + 1, "on", i, True, True))
    for side in SIDES:
        for p in out[side]:
            out[side][p].sort(key=lambda f: (f.pos, f.row))
    both = tuple(sorted(set(out["home"]) & set(out["away"])))
    for p in both:                                 # a player id on both teams: no fact of his is usable
        out["home"].pop(p, None)
        out["away"].pop(p, None)
    return Facts({s: dict(out[s]) for s in SIDES}, sorted(jitter), both, sorted(set(doubts)))


def _first_window_after(pos: int) -> int:
    return pos // 2 if pos % 2 == 0 else pos // 2 + 1


def _last_window_before(pos: int) -> int:
    return pos // 2 - 1


def player_states(facts: list, n_windows: int) -> tuple:
    """Facts of one player -> ([state per window], [(first window, last window, row before, row after)] of the
    open stretches). A state is on, off or open."""
    state = [OFF] * n_windows
    opens = []
    if not facts:
        return state, opens
    first = facts[0]
    for w in range(0, min(_last_window_before(first.pos), n_windows - 1) + 1):
        state[w] = ON if first.pre else OFF
    for a, b in zip(facts, facts[1:]):
        lo, hi = _first_window_after(a.pos), min(_last_window_before(b.pos), n_windows - 1)
        if lo > hi:
            continue
        if a.post == b.pre:
            for w in range(lo, hi + 1):
                state[w] = ON if a.post else OFF
        else:
            for w in range(lo, hi + 1):
                state[w] = OPEN
            opens.append((lo, hi, a.row, b.row))
    last = facts[-1]
    for w in range(_first_window_after(last.pos), n_windows):
        state[w] = ON if last.post else OFF
    for f in facts:                                # an act in a window is the strongest fact about that window
        if f.pos % 2 == 1 and 0 <= f.pos // 2 < n_windows:
            state[f.pos // 2] = ON
    return state, opens


def _support(facts: list, w: int) -> tuple:
    """The rows that say where one player is in window w: his last fact at or before it, his first one after."""
    before = [f for f in facts if _first_window_after(f.pos) <= w or f.pos == 2 * w + 1]
    after = [f for f in facts if f.pos > 2 * w + 1]
    return tuple(f.row for f in (before[-1:] + after[:1]))


def merge(side: str, rows: list, reason: str) -> Lineup:
    """Several line-ups that may each be the one in force -> one answer. Certain only when they are the same
    certain five; else the players common to all are kept and every other possible player is a candidate."""
    first = rows[0]
    if all(r.status == CERTAIN and set(r.players) == set(first.players) for r in rows):
        return first
    sure = set(first.players)
    for r in rows[1:]:
        sure &= set(r.players)
    possible = set().union(*(r.possible for r in rows))
    closed = all(r.closed for r in rows)
    reasons = tuple(dict.fromkeys([reason] + [x for r in rows for x in r.reasons]))
    used = tuple(sorted({x for r in rows for x in r.rows}))
    return Lineup(side, first.window, CANDIDATES if closed else UNKNOWN, tuple(sorted(sure)),
                  tuple(sorted(possible - sure)), closed, reasons, used)


DOUBT_REASON = ("an act lies on the wrong side of the player's own substitution: the rows of that stop may be late "
                "or its clock reading off")


def unconfirmed_after_break(per: dict, states: dict, breaks: list) -> dict:
    """A period that starts without a substitution row of the team: the rows say nothing about its line-up there
    (the same five went on, or the change was not keyed). A player the rows carry across such a break is
    confirmed by his own next row in that period (an act, or going out). Without one he is not confirmed.
    breaks: [(stop of the period start, last window of that period)]. -> {player: [(first window, last window)]}."""
    out = {}
    for k, last_w in breaks:
        if any(f.pos in (2 * k, 2 * k - 1) and f.kind in ("in", "out") for fl in per.values() for f in fl):
            continue                               # the team has rows at this break
        for p, fl in per.items():
            if k >= len(states[p]) or states[p][k] != ON:
                continue
            nxt = next((f for f in fl if f.pos > 2 * k), None)
            if nxt is not None and nxt.pre and nxt.pos <= 2 * last_w + 2:
                continue                           # his own next row of the period has him on
            end = last_w if nxt is None else min(last_w, _last_window_before(nxt.pos))
            if end >= k:
                out.setdefault(p, []).append((k, end))
    return out


def lineups(facts: Facts, n_windows: int, first_floor: dict | None = None, breaks: list | None = None) -> dict:
    """-> {side: [Lineup per window]}. first_floor: {side: player ids of the first row's on-floor list}.
    breaks: [(stop of a period start after the first, last window of that period)]."""
    out = {}
    for side in SIDES:
        per = facts.by_side[side]
        states = {p: player_states(fl, n_windows)[0] for p, fl in per.items()}
        carried = set()                            # (player, window): on by the rows, not confirmed after a break
        for p, spans in unconfirmed_after_break(per, states, breaks or []).items():
            for lo, hi in spans:
                carried.update((p, w) for w in range(lo, hi + 1) if states[p][w] == ON)
        unconfirmed_windows = {w for _, w in carried}
        acted = defaultdict(set)                   # window -> players with an act in it
        for p, fl in per.items():
            for f in fl:
                if f.pos % 2 == 1 and f.kind == "on":
                    acted[f.pos // 2].add(p)
        from_floor = set()
        if n_windows and sum(1 for p in states if states[p][0] == ON) < FIVE:
            # the rows name fewer than five at the tip: the provider's own list of the first row gives candidates
            for p in (str(q) for q in (first_floor or {}).get(side, [])):
                if p not in states:                # he has no row at all in the game
                    states[p] = [OPEN] * n_windows
                    from_floor.add(p)
                elif states[p][0] == OFF:          # his first row brings him on, yet the provider lists him at the tip
                    for w in range(0, min(_last_window_before(per[p][0].pos), n_windows - 1) + 1):
                        states[p][w] = OPEN
                    from_floor.add(p)
        rows_out = []
        for w in range(n_windows):
            on = sorted(p for p in states if states[p][w] == ON)
            op = sorted(p for p in states if states[p][w] == OPEN)
            rows = tuple(sorted({r for p in on + op for r in _support(per.get(p, []), w)}))
            if len(on) == FIVE and not op and w not in unconfirmed_windows:
                rows_out.append(Lineup(side, w, CERTAIN, tuple(on), (), True, (), rows))
                continue
            reasons = []
            if w in unconfirmed_windows:
                # the place of a carried player may be held by any teammate the rows have on the bench
                loose = [p for p in on if (p, w) in carried]
                bench = [p for p in states if states[p][w] == OFF]
                reasons.append("the period started without a substitution row of this team and %d player(s) carried "
                               "over have no later row in it" % len(loose))
                if len(on) > FIVE:
                    reasons.append("the rows put %d players on the court" % len(on))
                sure = tuple(p for p in on if p not in loose) if len(on) <= FIVE else tuple(
                    p for p in on if p in acted[w])
                cand = tuple(p for p in on if p not in sure) + tuple(op) + tuple(sorted(bench))
                rows_out.append(Lineup(side, w, CANDIDATES, sure, cand, True, tuple(reasons), rows))
                continue
            if any(p not in from_floor for p in op):
                reasons.append("rows of a player contradict each other (a row missing, late or with the wrong name)")
            if any(p in from_floor for p in op):
                reasons.append("fewer than five named at the tip: candidates from the provider's on-floor list")
            if len(on) > FIVE:
                reasons.append("the rows put %d players on the court" % len(on))
                sure = tuple(p for p in on if p in acted[w])
                cand = tuple(p for p in on if p not in acted[w]) + tuple(op)
                rows_out.append(Lineup(side, w, CANDIDATES, sure, cand, True, tuple(reasons), rows))
            elif len(on) + len(op) < FIVE:
                reasons.append("the rows name only %d player(s)" % (len(on) + len(op)))
                rows_out.append(Lineup(side, w, UNKNOWN, tuple(on), tuple(op), False, tuple(reasons), rows))
            else:
                rows_out.append(Lineup(side, w, CANDIDATES, tuple(on), tuple(op), True, tuple(reasons), rows))
        base = list(rows_out)
        for d_side, w, stop, row in facts.doubts:  # the stop's changes may belong before or after this window
            if d_side != side or not 0 <= w < n_windows:
                continue
            alt = stop if w < stop else stop - 1
            if not 0 <= alt < n_windows or alt == w:
                continue
            merged = merge(side, [base[w], base[alt]], DOUBT_REASON)
            if merged is not base[w]:
                merged.window = w
                merged.rows = tuple(sorted(set(merged.rows) | {row}))
                rows_out[w] = merge(side, [rows_out[w], merged], DOUBT_REASON) if rows_out[w] is not base[w] else merged
                rows_out[w].window = w
        out[side] = rows_out
    return out


def seconds_on_court(lineup_rows: list, windows: list) -> dict:
    """player -> (seconds in certain windows, seconds he may have played besides: windows that are not certain and
    hold him as a player or a candidate). Windows whose list is not closed are returned under the key None."""
    sure, maybe, open_s = defaultdict(float), defaultdict(float), 0.0
    for lu, w in zip(lineup_rows, windows):
        if lu.status == CERTAIN:
            for p in lu.players:
                sure[p] += w.length_s
        else:
            for p in lu.possible:
                maybe[p] += w.length_s
            if not lu.closed:
                open_s += w.length_s
    out = {p: (sure.get(p, 0.0), maybe.get(p, 0.0)) for p in set(sure) | set(maybe)}
    out[None] = (0.0, open_s)
    return out
