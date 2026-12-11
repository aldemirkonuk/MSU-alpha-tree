"""A made-up game in the shape of the source rows, with its truth.

Nothing here is a real game: team labels, player ids and names are invented, and the play is drawn from a seeded
random generator. The builder knows who is really on the floor after every row, so a test can ask the engine and
compare. Feed faults are switched on by name:

  missing_in     one substitution logs the player who leaves but not the one who enters
  missing_pair   one substitution is not logged at all; the player who entered scores later
  late_pair      one substitution is logged one stop late; the player who entered acts before his row
  wrong_name     one "subbing out" row names a teammate who stays on the floor
  no_break_rows  the changes at half-time are not logged
"""
from __future__ import annotations

import random

GAME_ID = 990001
LABEL = {"home": "Homers", "away": "Awayers"}
ROSTER = {"home": list(range(101, 111)), "away": list(range(201, 211))}
HALF = 1200


def other(side):
    return "away" if side == "home" else "home"


class Builder:
    def __init__(self, seed=1, faults=()):
        self.rng = random.Random(seed)
        self.faults = set(faults)
        self.done_faults = set()
        self.rows = []
        self.truth = []                       # (row index, {"home": frozenset, "away": frozenset}) after each row
        self.changes = []                     # (period, clock, {"home": frozenset, "away": frozenset}) after a real change
        self.fault_log = []                   # (fault, side, period, clock, detail)
        self.score = {"home": 0, "away": 0}
        self.period, self.clock = 1, HALF
        self.on = {s: set(ROSTER[s][:5]) for s in ("home", "away")}
        self.fouls = {}
        self.team_fouls = {"home": 0, "away": 0}
        self.n = 0
        self.pending_late = None              # rows held back to the next stop
        self.must_act = []                    # players who must do something soon (the entrant of an unlogged change)
        self.changes.append((1, HALF, self._snapshot()))

    # ------------------------------------------------------------------------------------------- rows
    def _snapshot(self):
        return {s: frozenset(self.on[s]) for s in ("home", "away")}

    def _floor(self):
        return [{"id": p, "name": f"Player {p}", "team": LABEL[s]} for s in ("home", "away") for p in sorted(self.on[s])]

    def row(self, ptype, side=None, text="", players=(), scoring=False, value=0, shot=None):
        self.n += 1
        mm, ss = divmod(self.clock, 60)
        self.rows.append({
            "gameId": GAME_ID, "gameSourceId": str(GAME_ID), "id": 5000000 + self.n,
            "sourceId": str(7000000000 + self.n), "playType": ptype,
            "isHomeTeam": None if side is None else side == "home", "team": LABEL.get(side),
            "homeScore": self.score["home"], "awayScore": self.score["away"], "period": self.period,
            "clock": f"{mm}:{ss:02d}", "secondsRemaining": self.clock, "scoringPlay": bool(scoring),
            "shootingPlay": shot is not None, "scoreValue": value, "wallclock": None, "playText": text,
            "participants": [{"id": p, "name": f"Player {p}"} for p in players], "shotInfo": shot,
            "onFloor": self._floor(),
        })
        self.truth.append((len(self.rows) - 1, self._snapshot()))
        return self.rows[-1]

    def pick(self, side, exclude=()):
        if self.must_act and self.must_act[0][0] == side and self.must_act[0][1] in self.on[side]:
            return self.must_act.pop(0)[1]
        return self.rng.choice(sorted(self.on[side] - set(exclude)))

    def tick(self, lo=6, hi=22):
        self.clock = max(1, self.clock - self.rng.randint(lo, hi))

    # ----------------------------------------------------------------------------------------- events
    def shot_info(self, side, shooter, made, three, helper=None):
        attack_high = (side == "home") == (self.period == 1)
        depth = self.rng.uniform(230, 280) if three else self.rng.uniform(10, 150)
        x = 940 - 52.5 - depth if attack_high else 52.5 + depth
        return {"shooter": {"id": shooter, "name": f"Player {shooter}"}, "made": made,
                "range": "three_pointer" if three else "jumper", "assisted": helper is not None,
                "assistedBy": {"id": helper, "name": f"Player {helper}"} if helper else None,
                "location": {"x": round(x, 1), "y": round(self.rng.uniform(40, 460), 1)}}

    def substitution(self, side, n=1, log="full", keep=()):
        n = min(n, len(self.on[side] - set(keep)))
        outs = self.rng.sample(sorted(self.on[side] - set(keep)), n)
        ins = self.rng.sample(sorted(set(ROSTER[side]) - self.on[side]), n)
        rows = []
        for i, (o, p) in enumerate(zip(outs, ins)):
            self.on[side].discard(o)
            self.on[side].add(p)
            named = o
            if log == "wrong_name" and i == 0:
                named = self.rng.choice(sorted(self.on[side] - {p}))
            rows.append(("out", named))
            if not (log == "missing_in" and i == 0):
                rows.append(("in", p))
        self.changes.append((self.period, self.clock, self._snapshot()))
        if log == "missing_pair":
            self.must_act += [(side, p) for p in ins]
            return outs, ins
        if log == "late_pair":
            self.pending_late = (side, rows)
            self.must_act += [(side, p) for p in ins]
            return outs, ins
        for kind, p in rows:
            self.row("Substitution", side, f"Player {p} subbing {kind} for {LABEL[side]}", [p])
        return outs, ins

    def flush_late(self):
        if self.pending_late and not self.must_act:
            side, rows = self.pending_late
            for kind, p in rows:
                self.row("Substitution", side, f"Player {p} subbing {kind} for {LABEL[side]}", [p])
            self.pending_late = None

    def stop(self, keep=()):
        """A stop of play: late rows arrive, and substitutions may happen. keep: players who stay on (the shooter
        of the free throws that follow)."""
        self.flush_late()
        if self.must_act or self.pending_late:
            return                                    # keep the floor still until the unlogged change shows
        for side in ("home", "away"):
            if self.rng.random() < 0.35:
                log = "full"
                for fault in ("missing_in", "missing_pair", "late_pair", "wrong_name"):
                    if fault in self.faults and fault not in self.done_faults and self.period == 1 and self.clock < 900:
                        log = fault
                        self.done_faults.add(fault)
                        break
                n = 1 if log != "full" else self.rng.choice((1, 1, 2, 3, 5))
                outs, ins = self.substitution(side, n, log, keep)
                if log != "full":
                    self.fault_log.append((log, side, self.period, self.clock, {"out": outs, "in": ins}))
                    return

    def possession(self, off):
        """One trip. Returns the side with the ball next."""
        de = other(off)
        self.tick()
        u = self.rng.random()
        if u < 0.45:
            shooter = self.pick(off)
            three = self.rng.random() < 0.35
            helper = self.pick(off, [shooter]) if self.rng.random() < 0.5 else None
            pts = 3 if three else 2
            self.score[off] += pts
            self.row("JumpShot", off, f"Player {shooter} makes jumper", [shooter] + ([helper] if helper else []),
                     True, pts, self.shot_info(off, shooter, True, three, helper))
            return de
        if u < 0.75:
            shooter = self.pick(off)
            three = self.rng.random() < 0.35
            self.row("JumpShot", off, f"Player {shooter} misses jumper", [shooter], False, 3 if three else 2,
                     self.shot_info(off, shooter, False, three))
            self.clock = max(1, self.clock - 2)
            if self.rng.random() < 0.7:
                self.row("Defensive Rebound", de, f"Player rebound", [self.pick(de)])
                return de
            self.row("Offensive Rebound", off, f"Player rebound", [self.pick(off)])
            return off
        if u < 0.87:
            fouler, shooter = self.pick(de), self.pick(off)
            self.fouls[fouler] = self.fouls.get(fouler, 0) + 1
            self.team_fouls[de] += 1
            self.row("PersonalFoul", de, f"Foul on Player {fouler}", [fouler])
            self.stop(keep=(shooter,))
            made_last = False
            for k in (1, 2):
                made_last = self.rng.random() < 0.7
                if made_last:
                    self.score[off] += 1
                self.row("MadeFreeThrow", off,
                         f"Player {shooter} {'makes' if made_last else 'misses'} free throw {k} of 2", [shooter],
                         made_last, 1)
            if not made_last:
                self.clock = max(1, self.clock - 2)
                self.row("Defensive Rebound", de, "Player rebound", [self.pick(de)])
            return de
        if u < 0.95:
            loser = self.pick(off)
            if self.rng.random() < 0.5:
                self.row("Lost Ball Turnover", off, f"Player {loser} bad pass turnover", [loser])
                self.row("Steal", de, f"Player steal", [self.pick(de)])
            else:
                self.row("Lost Ball Turnover", off, f"Player {loser} traveling turnover", [loser])
                self.stop()
            return de
        self.row("OfficialTVTimeOut", None, "Official TV Timeout")
        self.stop()
        return off

    def play(self):
        self.row("Jumpball", None, "Start game")
        self.row("Jumpball", "home", f"Jump Ball won by {LABEL['home']}", [min(self.on["home"])])
        ball = "home"
        while self.clock > 26:
            ball = self.possession(ball)
        self.clock = 0
        self.row("End Period", None, "End of 1st half")
        # the break: both teams may change, logged as substitution rows at 20:00 of the second half
        self.period, self.clock = 2, HALF
        self.pending_late, self.must_act = None, []
        for side in ("home", "away"):
            outs = self.rng.sample(sorted(self.on[side]), 2)
            ins = self.rng.sample(sorted(set(ROSTER[side]) - self.on[side]), 2)
            for o, p in zip(outs, ins):
                self.on[side].discard(o)
                self.on[side].add(p)
            self.changes.append((2, HALF, self._snapshot()))
            if "no_break_rows" in self.faults:
                self.fault_log.append(("no_break_rows", side, 2, HALF, {"out": outs, "in": ins}))
                continue
            for o, p in zip(outs, ins):
                self.row("Substitution", side, f"Player {o} subbing out for {LABEL[side]}", [o])
                self.row("Substitution", side, f"Player {p} subbing in for {LABEL[side]}", [p])
        ball = "away"                              # the arrow: the team that lost the tip
        while self.clock > 26:
            ball = self.possession(ball)
        self.clock = 0
        self.row("End Period", None, "End of 2nd half")
        self.row("End Game", None, "End of Game")
        return self


def record_of(b: Builder) -> dict:
    return {"id": GAME_ID, "sourceId": str(GAME_ID), "status": "final", "season": 2099, "neutralSite": False,
            "homeTeamId": 1, "awayTeamId": 2, "homeTeam": LABEL["home"], "awayTeam": LABEL["away"],
            "homePoints": b.score["home"], "awayPoints": b.score["away"]}


def game(seed=1, faults=()):
    """-> (game record, play rows, builder with the truth)."""
    b = Builder(seed, faults).play()
    return record_of(b), b.rows, b


def truth_at(b: Builder, period: int, clock: float) -> dict:
    """Who was really on the floor in live play at a clock reading (not on the reading of a change)."""
    cur = b.changes[0][2]
    for p, c, snap in b.changes:
        if (p, -c) < (period, -clock):
            cur = snap
    return cur
