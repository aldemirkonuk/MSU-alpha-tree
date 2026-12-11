"""The source returns the rows of one clock reading in another order on every call, and the lists inside a row
too. Nothing the engine says may depend on it."""
import random

import pytest

import reason_synth as synth
from msu_alpha.reason import GameEngine


def shuffled(plays, seed):
    rng = random.Random(seed)
    groups, out = {}, []
    for r in plays:
        groups.setdefault((r["period"], r["secondsRemaining"]), []).append(r)
    for key in sorted(groups, key=lambda k: (k[0], -k[1])):
        grp = [dict(r, participants=rng.sample(r["participants"], len(r["participants"])),
                    onFloor=rng.sample(r["onFloor"], len(r["onFloor"]))) for r in groups[key]]
        # the shooter of a try is participants[0] in the source: keep it first, as the source does
        for r, src in zip(grp, groups[key]):
            if src["shotInfo"]:
                r["participants"] = src["participants"]
        rng.shuffle(grp)
        out.extend(grp)
    return out


def signature(e):
    """Everything the engine answers, in a form that does not hold a row position."""
    ids = [r["id"] for r in e.rows]
    lineups = {s: [(lu.status, lu.players, lu.candidates, lu.closed) for lu in e.lineup[s]] for s in ("home", "away")}
    wins = [(w.period, w.start_clock_s, w.end_clock_s, tuple(sorted(ids[i] for i in w.rows))) for w in e.windows]
    stops = [(d.period, d.clock_s, tuple(sorted(d.causes)), tuple(sorted(ids[i] for i in d.rows))) for d in e.stops]
    anchors = sorted((a.event_id, a.player, a.kind, a.side, a.strength, a.window, a.stop, a.points,
                      None if a.place is None else (a.place.x_m, a.place.y_m, a.place.kind)) for a in e.all_anchors)
    states = {}
    for i, r in enumerate(e.rows):
        st = e.state(event=i)
        states[r["id"]] = (sorted((k, str(v)) for k, v in st.values.items()), sorted(st.certainty.items()))
    grid = [(t, sorted((k, str(v)) for k, v in e.state(float(t)).values.items()),
             e.on_court("home", float(t)).players, e.on_court("away", float(t)).status,
             e.same_ten_window(float(t)).window) for t in range(0, 2400, 37)]
    return {"lineups": lineups, "windows": wins, "stops": stops, "anchors": anchors, "states": states, "grid": grid,
            "tally": e.tally(), "summary": e.summary()}


@pytest.mark.parametrize("seed,faults", [(1, ()), (2, ()), (3, ("wrong_name",)), (4, ("late_pair",)),
                                         (5, ("missing_pair",))])
def test_rows_shuffled_inside_a_second_give_the_same_engine(packs, params, seed, faults):
    record, plays, _ = synth.game(seed, faults)
    base = signature(GameEngine(record, plays, packs, params))
    for n in (11, 12, 13):
        again = signature(GameEngine(record, shuffled(plays, n), packs, params))
        for part in base:
            assert again[part] == base[part], f"{part} depends on the order of rows inside a clock reading"
    assert signature(GameEngine(record, list(reversed(plays)), packs, params)) == base
