"""Stage lineup_stints: the lineup segments of each side -> one stint per lineup value (lineage class range)."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from msu_alpha.lake import keys
from msu_alpha.lake.paths import PASS

LINEUP_DIMS = {"lineup_home": "home", "lineup_away": "away"}
INVARIANTS_PATH = "config/invariants.yaml"
CONFIG = [(INVARIANTS_PATH, ["constants.half_length_s", "constants.extra_period_length_s"])]
REGULATION_PERIODS = 2
_C = {}


def period_lengths_ds(repo) -> tuple:
    """(half, extra period) in deciseconds, read from the two declared keys only."""
    ck = str(repo)
    if ck not in _C:
        import yaml

        c = yaml.safe_load((Path(repo) / INVARIANTS_PATH).read_text(encoding="utf-8"))["constants"]
        _C[ck] = (c["half_length_s"] * 10, c["extra_period_length_s"] * 10)
    return _C[ck]


def period_len_ds(period: int, lengths: tuple) -> int:
    return lengths[0] if period <= REGULATION_PERIODS else lengths[1]


def elapsed_ds(period: int, gc_ds: int, lengths: tuple) -> int:
    return sum(period_len_ds(p, lengths) for p in range(1, period)) + period_len_ds(period, lengths) - gc_ds


def stint_slice(segments: list) -> list:
    rows = sorted((s for s in segments if s["dimension"] in LINEUP_DIMS),
                  key=lambda s: (s["dimension"], s["from_period"], -s["from_gc_ds"], s["from_order"]))
    return [[s["dimension"], s["value"], s["from_period"], s["from_gc_ds"], s["to_period"], s["to_gc_ds"],
             s["opened_by_transition_id"]] for s in rows]


def inputs(ctx):
    return [("state_segments", keys.content_hash(stint_slice(ctx.rows["state_segments"])), ctx.src("state_segments")),
            ("games", keys.content_hash({"game_id": ctx.game["game_id"]}), ctx.src("games"))]


def run(ctx):
    gid, out, num = ctx.game["game_id"], [], Counter()
    lengths = period_lengths_ds(ctx.repo)
    sl = stint_slice(ctx.rows["state_segments"])
    for n, (dim, value, fp, fg, tp, tg, tid) in enumerate(sl):
        side = LINEUP_DIMS[dim]
        nxt = sl[n + 1] if n + 1 < len(sl) and sl[n + 1][0] == dim else None
        num[side] += 1
        out.append({"game_id": gid, "pass": PASS, "stint_key": keys.det_id("st", gid, PASS, side, tid),
                    "stint_num": num[side], "side": side, "lineup": value,
                    "n_players": len([p for p in value.split("|") if p]), "start_transition_id": tid,
                    "end_transition_id": nxt[6] if nxt else None, "from_period": fp, "from_gc_ds": fg, "to_period": tp,
                    "to_gc_ds": tg, "duration_ds": elapsed_ds(tp, tg, lengths) - elapsed_ds(fp, fg, lengths)})
    return {"lineup_stints": out}, {"stints": len(out)}
