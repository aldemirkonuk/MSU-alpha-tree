"""Neutral play rows to typed state transitions (config/state_machine.yaml, pass pbp_only).

One walk over the rows of a game. The walk holds the full state, writes one transition per change and counts
every place where the rows and the machine disagree (a break). It reads neutral rows (state/adapter.py): no team
name, no team id. The play types and the wordings it keys on are those of the source (pbp_mapping of the pack).

This is the production form of the K09 reference fold. It reproduces that fold transition for transition; the
state-machine proposals (SP-4 to SP-7, HP-5, HP-6) are not applied here (docs/build/STREAM_E.md, slice E1b).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from msu_alpha.state.adapter import other
from msu_alpha.state.machine import LIVE_FLOWS, Machine

FG_TYPES = frozenset({"JumpShot", "LayUpShot", "DunkShot", "TipShot", "HookShot"})
REBOUND_TYPES = ("Offensive Rebound", "Defensive Rebound", "Dead Ball Rebound")
TIMEOUT_TYPES = ("OfficialTVTimeOut", "ShortTimeOut", "RegularTimeOut")
FOUL_TYPES = ("PersonalFoul", "Technical Foul")
_NOT_LIVE_ROWS = ("Substitution",) + TIMEOUT_TYPES
_FT_NUMBER = re.compile(r"(\d) of (\d)")

ORD03_NOTE = "ORD-03 rows moved inside an instant"


@dataclass
class Transition:
    ttype: str
    subtype: str | None
    period: int
    gc_ds: int
    team: str
    changes: dict
    flow_from: str
    flow_to: str
    source_event_id: str | None
    inferred: bool = False
    player_ids: list = field(default_factory=list)
    order_index: int = 0
    transition_id: str = ""
    snapshot: dict = field(default_factory=dict, repr=False)   # the walk's full state after the transition


def ft_k_of_n(text):
    m = _FT_NUMBER.search(text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def _kn(row) -> tuple:
    return ft_k_of_n(row["text"]) or (1, 1)


def is_missed_try(p) -> bool:
    return (p["ptype"] in FG_TYPES and not p["scoring"]) or p["ptype"] == "Block Shot"


def score_total(p) -> int:
    return int(p["home_score"] or 0) + int(p["away_score"] or 0)


def instant_of(p) -> tuple:
    return (p["period"], p["clock_s"])


def floor_lineups(row) -> tuple:
    """(home, away) lineups of a row: the player ids of each side, sorted as strings, joined with "|"."""
    h, a = [], []
    for p in row["floor"]:
        (h if p["side"] == "home" else a).append(str(p["id"]))
    return "|".join(sorted(h)), "|".join(sorted(a))


def reorder(plays: list, notes: Counter) -> list:
    """ORD-03 (pbp_mapping.ordering_fixes): the order of the source inside one game-clock second is unreliable (free
    throws listed 2 of 2 before 1 of 2, substitutions before the whistle that stopped play, End Game before the
    last rebound). Inside each instant, sort by the row's score total (scores after an event never fall), then by
    event logic, then by the free-throw number, then by the order the rows came in. With canonical input order
    that last key is the source's own play id, so the result does not depend on the order received."""
    out, i = [], 0
    last_live = None                        # the last row so far that is not a substitution or a timeout
    while i < len(plays):
        j = i
        key = instant_of(plays[i])
        while j < len(plays) and instant_of(plays[j]) == key:
            j += 1
        grp = plays[i:j]
        pending_try = last_live is not None and is_missed_try(last_live) and last_live["period"] == key[0]
        pending_team = last_live["side"] if pending_try else None
        if pending_try and last_live["ptype"] == "Block Shot":
            pending_team = other(last_live["side"])
        ft_teams_by_score = defaultdict(set)
        missed_last = defaultdict(int)
        for p in grp:
            if p["ptype"] == "MadeFreeThrow":
                ft_teams_by_score[score_total(p)].add(p["side"])
                kn = _kn(p)
                if not p["scoring"] and kn[0] == kn[1]:
                    missed_last[score_total(p)] += 1
        cls = {}
        reb_order = sorted((idx for idx, p in enumerate(grp) if p["ptype"] in REBOUND_TYPES),
                           key=lambda idx: (score_total(grp[idx]), idx))
        first_reb = reb_order[0] if (pending_try and reb_order) else None
        late_reb_teams = defaultdict(set)   # score -> sides with a rebound of a missed last free throw
        max_n = max((_kn(p)[1] for p in grp if p["ptype"] == "MadeFreeThrow"), default=0)
        for idx, p in enumerate(grp):
            pt = p["ptype"]
            if pt == "Jumpball":
                c = 0
            elif pt in FG_TYPES:
                c = 1
            elif pt == "Block Shot":
                c = 2
            elif pt in REBOUND_TYPES:
                if idx == first_reb and (pt != "Offensive Rebound" or p["side"] == pending_team):
                    # resolves the try left open by the previous instant; a putback or tip comes after it
                    putback = pt == "Offensive Rebound" and any(
                        q["ptype"] in FG_TYPES and q["side"] == p["side"] for q in grp)
                    c = 0.5 if putback else 3
                elif missed_last[score_total(p)]:
                    c = 8
                    late_reb_teams[score_total(p)].add(p["side"])
                else:
                    c = 3
            elif pt in ("Steal", "Lost Ball Turnover"):
                c = 4
            elif pt in FOUL_TYPES:
                fts = ft_teams_by_score[score_total(p)]
                # a foul whose free throws are not in this score group, while the other side shoots here, comes after
                c = 8.5 if (fts and other(p["side"]) not in fts and p["side"] in fts) else 5
            elif pt == "Substitution" and max_n:
                # scores after the event place substitutions between or after the attempts; with equal scores they
                # come after a made last attempt and before a missed one (after a missed last attempt the ball is live)
                c = 7 if missed_last[score_total(p)] else 7.9
            elif pt in TIMEOUT_TYPES or pt == "Substitution" or pt.startswith("Coach's Challenge"):
                c = 6
            elif pt == "MadeFreeThrow":
                c = 7
            elif pt == "End Period":
                c = 9
            elif pt == "End Game":
                c = 10
            else:
                c = 6
            cls[idx] = c
        for idx, p in enumerate(grp):
            # a team timeout by the side that rebounded a missed last free throw comes after that rebound
            if p["ptype"] in ("ShortTimeOut", "RegularTimeOut") and p["side"] in late_reb_teams[score_total(p)]:
                cls[idx] = 8.2

        def sort_key(ip):
            idx, p = ip
            if p["ptype"] == "MadeFreeThrow":
                k = _kn(p)[0]
            elif p["ptype"] == "Substitution" and max_n and missed_last[score_total(p)]:
                k = max_n - 0.5
            else:
                k = 0
            return (score_total(p), cls[idx], k, idx)

        srt = [p for _, p in sorted(enumerate(grp), key=sort_key)]
        moved = sum(1 for a, b in zip(grp, srt) if a is not b)
        if moved:
            notes[ORD03_NOTE] += moved
        out.extend(srt)
        for p in srt:
            if p["ptype"] not in _NOT_LIVE_ROWS:
                last_live = p
        i = j
    return out


class Typer:
    """Walks the rows once, keeping the full state, and writes typed transitions.

    After run(): transitions (with the state after each one), breaks and notes (counters), where (break kind ->
    indexes into plays of the row being typed when the break was counted), plays (the rows in ORD-03 order),
    state and flow (as the walk left them)."""

    def __init__(self, machine: Machine):
        self.m = machine
        self.transitions: list[Transition] = []
        self.breaks: Counter = Counter()
        self.notes: Counter = Counter()
        self.where: dict = defaultdict(list)
        self.plays: list = []
        self.cur = None
        self.state: dict = {}
        self.flow = "none"
        self.resume = "S2"          # flow to return to after a timeout or review
        self.ap_pending = False     # the restart is an alternating-possession throw-in
        self.to_left: dict = {}     # side -> {to30, to60}
        self.lu: dict = {}          # side -> set of player ids on the floor, from the substitution rows

    # -- counters ---------------------------------------------------------------------------------
    def _break(self, kind: str) -> None:
        self.breaks[kind] += 1
        self.where[kind].append(self.cur)

    def _note(self, kind: str) -> None:
        self.notes[kind] += 1

    # -- emit -------------------------------------------------------------------------------------
    def emit(self, ttype, period, clock_s, event_id, changes, team="none", subtype=None, flow_to=None,
             inferred=False, players=()):
        spec = self.m.spec(ttype)
        allowed = spec["allowed_from"]
        if allowed != "any" and self.flow not in allowed and ttype != "T00":
            self._break(f"TRN-03 {ttype} from {self.flow}")
        listed = spec["changes"]
        clean = {}
        for dim, val in changes.items():
            base = dim.split(":")[0]
            if base not in self.m.pbp_dims:
                continue
            if listed != "all" and base not in listed:
                self._break(f"TRN-02 {ttype} changes {base}")
            if self.state.get(dim) != val:
                clean[dim] = val
        if flow_to is not None and flow_to != self.flow:
            clean["flow_state"] = flow_to
        for d, v in clean.items():
            self.state[d] = v
        f_from, self.flow = self.flow, flow_to or self.flow
        t = Transition(ttype, subtype, period, int(clock_s) * 10, team, clean, f_from, self.flow,
                       str(event_id) if event_id is not None else None, inferred, list(players))
        t.snapshot = dict(self.state)
        self.transitions.append(t)
        return t

    def _emit_row(self, ttype, row, changes, **kw):
        return self.emit(ttype, row["period"], row["clock_s"], row["id"], changes, **kw)

    # -- helpers ----------------------------------------------------------------------------------
    def new_possession(self, side, ch=None):
        ch = ch if ch is not None else {}
        ch["possession_team"] = side
        ch["possession_seq"] = self.state.get("possession_seq", 0) + 1
        ch["chance_seq"] = self.state.get("chance_seq", 0) + 1
        return ch

    def resume_if_paused(self, row):
        if self.flow in ("S9", "S10"):
            target = self.resume
            self._emit_row("T26", row, {
                "stoppage": "none" if target == "S2" else self.state.get("stoppage"),
                "restart_pending": {"S2": "throw_in", "S8": "free_throw"}.get(target, self.state.get("restart_pending")),
            }, flow_to=target, inferred=True)
            self._note("T26 inferred")

    def go_live(self, row):
        """Infer T15 (throw-in completed) when a live-play event follows a pending throw-in."""
        self.resume_if_paused(row)
        if self.flow in ("S2", "S7"):
            ch = {"ball_status": "live", "restart_pending": "none", "stoppage": "none",
                  "team_control": self.state.get("possession_team", "none"), "game_clock_running": "running"}
            if self.ap_pending:
                ch["arrow"] = other(self.state.get("possession_team", "none"))
                self.ap_pending = False
            if self.flow == "S7":
                self._break("TRN-03 T15 from S7 (no restart typed before live play)")
                self.flow = "S2"
            self._emit_row("T15", row, ch, team=self.state.get("possession_team", "none"), flow_to="S3", inferred=True)
            self._note("T15 inferred")

    # -- main walk --------------------------------------------------------------------------------
    def run(self, plays: list, final_scores: tuple) -> list:
        if not plays:
            raise IndexError("a game without play rows cannot be folded (pbp_status missing)")
        plays = reorder(plays, self.notes)
        tos = self.m.timeouts
        first = plays[0]
        h, a = floor_lineups(first)
        self.to_left = {s: {"to30": tos["to30_per_game"], "to60": tos["to60_per_game"]} for s in ("home", "away")}
        total = tos["to30_per_game"] + tos["to60_per_game"]
        init = {"period_phase": "pregame", "period": 0, "ball_status": "dead", "team_control": "none",
                "possession_team": "none", "possession_seq": 0, "chance_seq": 0, "restart_pending": "jump_ball",
                "stoppage": "none", "game_clock_running": "stopped", "score_home": 0, "score_away": 0,
                "team_fouls_home": 0, "team_fouls_away": 0, "timeouts_left_home": total, "timeouts_left_away": total,
                "challenge_available_home": True, "challenge_available_away": True, "arrow": "none",
                "lineup_home": h, "lineup_away": a}
        self.emit("T00", 1, first["clock_s"], None, init, flow_to="S0")
        cur_period = 1
        self.plays = plays
        groups = defaultdict(list)
        pos_in_group = {}
        for p in plays:
            g = groups[instant_of(p)]
            pos_in_group[id(p)] = len(g)
            g.append(p)
        self.lu = {"home": set(h.split("|")) if h else set(), "away": set(a.split("|")) if a else set()}
        for i, row in enumerate(plays):
            self.cur = i
            pt, side, text = row["ptype"], row["side"], row["text"]
            grp = groups[instant_of(row)]
            same = grp[pos_in_group[id(row)] + 1:]
            if row["period"] != cur_period:
                self._period_start(row, cur_period)
                cur_period = row["period"]
            if pt == "Jumpball":
                if text.startswith("Start game"):
                    self._emit_row("T01", row, {"period_phase": "period", "period": 1, "ball_status": "live",
                                                "restart_pending": "none", "game_clock_running": "running"},
                                   subtype="opening_tip", flow_to="S1")
                elif "won by" in text:
                    self._emit_row("T02", row, {**self.new_possession(side), "team_control": side, "arrow": other(side)},
                                   team=side, flow_to="S4")
                else:
                    self._note("annotation jump_ball_result")
            elif pt in FG_TYPES:
                self._shot(row, side, same)
            elif pt == "MadeFreeThrow":
                self._free_throw(row, side, text, same)
            elif pt in ("Offensive Rebound", "Defensive Rebound") and not row["participants"]:
                self._team_rebound(row, side, grp)
            elif pt == "Offensive Rebound":
                self.resume_if_paused(row)
                if side != self.state.get("possession_team"):
                    self._break("IV offensive rebound by the team without the ball")
                self._emit_row("T06", row, {"team_control": side, "chance_seq": self.state["chance_seq"] + 1,
                                            "game_clock_running": "running", "ball_status": "live"},
                               team=side, flow_to="S4")
            elif pt == "Defensive Rebound":
                self.resume_if_paused(row)
                ch = {"team_control": side, "game_clock_running": "running", "ball_status": "live"}
                if side != self.state.get("possession_team"):
                    self.new_possession(side, ch)
                else:
                    self._break("IV defensive rebound by the team with the ball")
                self._emit_row("T08", row, ch, team=side, flow_to="S3")
            elif pt == "Dead Ball Rebound":
                self._team_rebound(row, side, grp)
            elif pt == "Block Shot":
                self._note("annotation block")
            elif pt == "Steal":
                self.go_live(row)
                self._emit_row("T03", row, {**self.new_possession(side), "team_control": side}, team=side, flow_to="S3")
            elif pt == "Lost Ball Turnover":
                stolen = any(p["ptype"] == "Steal" and p["side"] == other(side) for p in grp)
                if stolen:
                    self._note("annotation turnover credited to a steal")
                else:
                    self.go_live(row)
                    if side != self.state.get("possession_team"):
                        self._break("IV turnover by the team without the ball")
                    ch = {"ball_status": "dead", "stoppage": "violation", "team_control": "none",
                          "restart_pending": "throw_in", "game_clock_running": "stopped"}
                    self._emit_row("T13", row, self.new_possession(other(side), ch), team=side, flow_to="S2")
            elif pt in FOUL_TYPES:
                self._foul(row, side, grp, same)
            elif pt in TIMEOUT_TYPES:
                self._timeout(row, side, pt)
            elif pt.startswith("Coach's Challenge"):
                self._challenge(row, side, text, pt)
            elif pt == "Substitution":
                self._sub_row(row, side, text)
                if any(p["ptype"] == "Substitution" for p in same):
                    continue    # one T22 per instant, written at its last substitution row
                if self.flow in LIVE_FLOWS:
                    self._break("TRN-03 T22 during live play (dead ball missing from PBP)")
                for s in ("home", "away"):
                    if len(self.lu[s]) != self.m.players_on_court:
                        self._break("IV lineup not 5 players after a substitution group")
                h2, a2 = "|".join(sorted(self.lu["home"])), "|".join(sorted(self.lu["away"]))
                # the on-floor list of a row is the lineup at the start of its instant: compare with the next instant
                nxt = next((p for p in plays[i + 1:] if instant_of(p) != instant_of(row)), None)
                if nxt is not None and floor_lineups(nxt) != (h2, a2):
                    self._note("lineup from substitution rows differs from the next row's onFloor")
                keep = self.flow
                self.flow = self.flow if self.flow not in LIVE_FLOWS else "S7"   # counted above; keep the walk going
                self._emit_row("T22", row, {"lineup_home": h2, "lineup_away": a2}, team=side, flow_to=self.flow)
                if keep in LIVE_FLOWS:
                    self.flow = keep
            elif pt == "End Period":
                self.resume_if_paused(row)
                self._emit_row("T20", row, {"ball_status": "dead", "stoppage": "period_end", "team_control": "none",
                                            "restart_pending": "none", "possession_team": "none",
                                            "game_clock_running": "stopped"}, flow_to="S11")
            elif pt == "End Game":
                self._emit_row("T24", row, {"period_phase": "final"}, flow_to="final")
            else:
                self._break(f"TRN-01 untyped playType {pt}")
            # lineup drift: at the first row of an instant the on-floor list must equal the lineup of the walk
            if grp[0] is row and pt != "Substitution":
                h3, a3 = floor_lineups(row)
                if (h3, a3) != (self.state.get("lineup_home"), self.state.get("lineup_away")) and h3 and a3:
                    self._break("IV onFloor at an instant start differs from the substitution-row lineup")
        self._final_checks(final_scores)
        return self.transitions

    # -- event handlers ---------------------------------------------------------------------------
    def _period_start(self, row, prev_period):
        if self.flow != "S11":
            self._break("IV period changed without End Period")
        ch = {"period_phase": "intermission", "stoppage": "intermission"}
        tos = self.m.timeouts
        if row["period"] == 2:
            ch.update(team_fouls_home=0, team_fouls_away=0)
            carry = tos["to30_carry_max_into_h2"]
            for s in ("home", "away"):
                self.to_left[s]["to30"] = min(self.to_left[s]["to30"], carry)
                ch[f"timeouts_left_{s}"] = self.to_left[s]["to30"] + self.to_left[s]["to60"]
        else:
            for s in ("home", "away"):
                self.to_left[s]["to30"] += tos["per_extra_period"]["to30"]
                ch[f"timeouts_left_{s}"] = self.to_left[s]["to30"] + self.to_left[s]["to60"]
        self.emit("T21", prev_period, 0, None, ch, flow_to="S0", inferred=True)
        if row["period"] == 2:
            side = self.state.get("arrow", "none")
            ch = {"period_phase": "period", "period": 2, "restart_pending": "throw_in", "stoppage": "none"}
            self.new_possession(side, ch)
            self.ap_pending = True
            self.emit("T01", 2, self.m.half_length_s, None, ch, team=side, subtype="second_half_ap_throw_in",
                      flow_to="S2", inferred=True)
        else:
            self.emit("T01", row["period"], self.m.extra_period_length_s, None,
                      {"period_phase": "period", "period": row["period"], "ball_status": "live",
                       "restart_pending": "none", "game_clock_running": "running"},
                      subtype="extra_period_tip", flow_to="S1", inferred=True)

    def _sub_row(self, row, side, text):
        ids = [str(p["id"]) for p in row["participants"] if "id" in p]
        if side not in ("home", "away") or not ids:
            self._break("IV substitution row without team or player")
            return
        if "subbing in" in text:
            self.lu[side].add(ids[0])
        elif "subbing out" in text:
            if ids[0] not in self.lu[side]:
                self._note("player subbed out who was not on the floor")
            self.lu[side].discard(ids[0])
        else:
            self._break("IV substitution text without in/out")

    def _team_rebound(self, row, side, grp):
        """Team rebound (no player): credit only, or the ball went out of bounds after a try (T13)."""
        missed_nonlast = any(p["ptype"] == "MadeFreeThrow" and not p["scoring"] and p["side"] == side
                             and _kn(p)[0] < _kn(p)[1] for p in grp)
        if self.flow == "S8" or missed_nonlast or self.flow not in ("S5", "S6"):
            self._note("annotation team_rebound_credit")
            return
        ch = {"ball_status": "dead", "restart_pending": "throw_in", "team_control": "none", "stoppage": "violation",
              "game_clock_running": "stopped"}
        if side in ("home", "away") and side != self.state.get("possession_team"):
            self.new_possession(side, ch)
        elif side == self.state.get("possession_team"):
            ch["chance_seq"] = self.state["chance_seq"] + 1      # ball out off the defence after a try: new chance (K08)
        self._emit_row("T13", row, ch, team=side, subtype="out_of_bounds_after_try", flow_to="S2")

    def _shot(self, row, side, same):
        self.go_live(row)
        if self.flow == "S5":
            self._note("shot follows an unresolved try (tip-in or putback)")
            self.flow = "S4"
        if side != self.state.get("possession_team"):
            self._break("IV shot by the team without the ball")
        self._emit_row("T04", row, {"team_control": "none"}, team=side, flow_to="S5",
                       players=[p["id"] for p in row["participants"] if "id" in p])
        if row["scoring"]:
            sh, sa = int(row["home_score"]), int(row["away_score"])
            delta = (sh - self.state["score_home"]) + (sa - self.state["score_away"])
            if delta not in (1, 2, 3) or delta != int(row["score_value"] or delta):
                self._break("IV score change not 1/2/3 or not the shot value")
            ch = {"score_home": sh, "score_away": sa, "ball_status": "dead", "restart_pending": "throw_in",
                  "team_control": "none"}
            if row["period"] >= 2 and row["clock_s"] * 10 <= self.m.clock_stops_after_fg_at_or_below_ds:
                ch["game_clock_running"] = "stopped"
            and_one = any(p["ptype"] == "MadeFreeThrow" and p["side"] == side for p in same)
            if not and_one:
                self.new_possession(other(side), ch)
            sub = {3: "three", 2: "two"}.get(int(row["score_value"] or 0), "two")
            self._emit_row("T05", row, ch, team=side, subtype=sub, flow_to="S2")

    def _free_throw(self, row, side, text, same):
        self.resume_if_paused(row)
        kn = ft_k_of_n(text)
        more = any(p["ptype"] == "MadeFreeThrow" and p["side"] == side for p in same)
        last = (kn[0] == kn[1]) if kn else not more
        if kn and kn[0] < kn[1] and not more:
            self._note("free-throw trip ends early (missed front end of one-and-one or rows missing)")
            last = True
        ch = {}
        if row["scoring"]:
            sh, sa = int(row["home_score"]), int(row["away_score"])
            if (sh - self.state["score_home"]) + (sa - self.state["score_away"]) != 1:
                self._break("IV free throw changed the score by other than 1")
            ch.update(score_home=sh, score_away=sa)
        if last and row["scoring"]:
            ch.update(restart_pending="throw_in", ball_status="dead")
            self.new_possession(other(side), ch)
            flow_to = "S2"
        elif last:
            ch.update(restart_pending="none", ball_status="live")
            flow_to = "S6"
        else:
            flow_to = "S8"
        self._emit_row("T12", row, ch, team=side, subtype="made" if row["scoring"] else "missed", flow_to=flow_to)

    def _foul(self, row, fouler, grp, same):
        self.resume_if_paused(row)
        fouled = other(fouler)
        pid = str((row["participants"] or [{}])[0].get("id", "team"))
        key = f"team_fouls_{fouler}"
        ch = {key: self.state.get(key, 0) + 1, f"player_fouls:{pid}": self.state.get(f"player_fouls:{pid}", 0) + 1,
              "ball_status": "dead", "stoppage": "foul", "team_control": "none", "game_clock_running": "stopped"}
        subtype = "technical_class_a" if row["ptype"] == "Technical Foul" else "personal"
        self._emit_row("T09", row, ch, team=fouler, subtype=subtype, flow_to="S7", players=[pid])
        fts = [p for p in same if p["ptype"] == "MadeFreeThrow" and p["side"] == fouled]
        shot = [p for p in grp if p["ptype"] in FG_TYPES and p["side"] == fouled]
        if not shot and fts and max(_kn(p)[1] for p in fts) == 1:
            # and-one whose made basket sits one second earlier
            prev = [p for p in self.plays[max(0, self.cur - 6):self.cur]
                    if p["period"] == row["period"] and p["clock_s"] - row["clock_s"] <= 1
                    and p["ptype"] in FG_TYPES and p["scoring"] and p["side"] == fouled]
            if prev:
                shot = prev[-1:]
                self._note("and-one with the basket one second before the foul")
        offensive = any(p["ptype"] == "Lost Ball Turnover" and p["side"] == fouler for p in grp) or \
            (fouler == self.state.get("possession_team") and self.flow in LIVE_FLOWS | {"S7"})
        nf = self.state[key]
        if fts:
            nmax = max(_kn(p)[1] for p in fts)
            if shot:
                sub = "and_one" if shot[-1]["scoring"] else (
                    "shooting_3" if int(shot[-1]["score_value"] or 2) == 3 else "shooting_2")
            elif nf < self.m.bonus_team_foul:
                # a fouled missed try is not a field-goal attempt in the scoring rules, so a 2- or 3-shot trip with
                # no shot row before the bonus is a shooting foul on a missed try
                if nmax in (2, 3):
                    sub = "shooting_3" if nmax == 3 else "shooting_2"
                    self._note("shooting foul on a missed try (no shot row, as scoring rules require)")
                else:
                    sub = "technical"
                    self._break("IV single free throw before the bonus with no shot (technical not typed?)")
            else:
                sub = "double_bonus" if nf >= self.m.double_bonus_team_foul else "one_and_one"
            self._emit_row("T10", row, {"restart_pending": "free_throw"}, team=fouled, subtype=sub, flow_to="S8")
        else:
            ch2 = {"restart_pending": "throw_in"}
            if offensive:
                if fouler == self.state.get("possession_team"):
                    self.new_possession(fouled, ch2)
            else:
                if nf >= self.m.bonus_team_foul and not shot:
                    self._note("defensive foul at or above 7 team fouls with no free throws (team-control or rows missing)")
                ch2["chance_seq"] = self.state["chance_seq"] + 1   # K08: a defensive foul resets the shot clock
                self._note("K08 new chance after a defensive foul (inferred)")
            self._emit_row("T11", row, ch2, team=fouled, flow_to="S2")

    def _timeout(self, row, side, pt):
        if self.flow in ("S9", "S10"):
            self._note("timeout directly after another stoppage")
        else:
            self.resume = self.flow if self.flow in ("S2", "S7", "S8") else "S2"
        ch = {"stoppage": "timeout_media" if pt == "OfficialTVTimeOut" else "timeout_team",
              "game_clock_running": "stopped"}
        sub = {"OfficialTVTimeOut": "media", "ShortTimeOut": "to30", "RegularTimeOut": "to60"}[pt]
        if pt != "OfficialTVTimeOut":
            kind = "to30" if pt == "ShortTimeOut" else "to60"
            if self.to_left[side][kind] > 0:
                self.to_left[side][kind] -= 1
            else:
                other_kind = "to60" if kind == "to30" else "to30"
                self.to_left[side][other_kind] -= 1
                self._note(f"{kind} called with none left (counted as {other_kind})")
            left = self.to_left[side]["to30"] + self.to_left[side]["to60"]
            if left < 0:
                self._break("IV timeouts left below 0")
            ch[f"timeouts_left_{side}"] = left
        if self.flow in ("S5", "S6"):
            self._break("TRN-03 timeout during a try or loose ball")
        self._emit_row("T16", row, ch, team=side, subtype=sub, flow_to="S9")

    def _challenge(self, row, side, text, pt):
        overturned = "(Overturned)" in text
        if overturned != ("Overturned" in pt):
            self._note("challenge outcome: playType and playText disagree (text used)")
        if self.flow not in ("S9", "S10"):
            self.resume = self.flow if self.flow in ("S2", "S7", "S8") else "S2"
        ch = {"stoppage": "challenge"}
        if not overturned:
            ch[f"challenge_available_{side}"] = False
            kind = "to30" if self.to_left[side]["to30"] > 0 else "to60"
            self.to_left[side][kind] -= 1
            ch[f"timeouts_left_{side}"] = self.to_left[side]["to30"] + self.to_left[side]["to60"]
        self._emit_row("T17", row, ch, team=side,
                       subtype="challenge_overturned" if overturned else "challenge_stands", flow_to="S10")

    def _final_checks(self, final_scores):
        if (self.state.get("score_home"), self.state.get("score_away")) != tuple(final_scores):
            self._break("IV final score differs from the games record")
        if self.flow != "final":
            self._break("IV game did not end in final")
