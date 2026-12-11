#!/usr/bin/env python3
"""Gold-v1 sampler: seeded, reproducible manifests for the label sets of config/gold_v1 (baseline 7).

What it does
  1. Picks the gold games from the pool by core game_pool.selection_rule (3 core, 1 hold, 1 source tier,
     3 extra, 9 light). A recording that carries items of the frozen gold v0 (R-VA-17) and got none of
     those roles is an interim game: held out like a coded game, and no part of gold-v1 draws from it.
     Every recording left is a development game: the development pool of docs/build/ARCHITECTURE.md
     section 4.1, split once, by game, into training games and holdout games. A development game
     carries no gold item of any version, not even a single one; the coded games and the interim games
     are the held-out register (D19). A recording added after the draw (the private list of added
     recordings) takes part in no draw: it gets the role the owner gave it and a code after the last
     drawn code, so no earlier code moves. Held out, it joins the register; a training game joins the
     training games of the development pool.
  2. Builds, for every set whose strata need no vision, the list of items to label: clock instants from
     the 1 fps clock map, events from the play-by-play, possessions from the play-by-play cut, stills and
     time windows for the vision sets. Strata that need detections are marked "after_detections" and say
     how they are filled.
  3. Writes the manifests (with real game keys and video times) to the PRIVATE folder and an aggregate
     report (targets against filled per stratum, counts per game code, seed, hashes) to the repo.

Determinism: no random generator. The place of an item in a draw is sha256(seed | scope | item id), so
the same pool and seed give the same manifest on every machine and Python version, and an item keeps its
place when other items join or leave the pool. All possession-level sets of a game walk ONE seeded order
(scope "possessions"), so the shared passes of the plan fall on the same possessions.

Inputs are plain dicts (see normalise_* and synthetic_pool); the private loader is the only part that
touches the private folder. Nothing here decodes video or calls a network.

CLI
  sampler.py --build              private pool -> private manifests + results/gold_test/sampler.json
  sampler.py --synthetic          build on the synthetic pool and print its reproducibility hash
  sampler.py --leak-check FILE    read a private clip, training or bake-off manifest (any text file that names
                                  recordings) and print, by code only, every held-out game it names; exit 1 if any
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime
import hashlib
import json
import os
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gllib  # noqa: E402

REPO = gllib.REPO
PRIVATE = Path(os.environ.get("GOLD_PRIVATE_DIR", Path.home() / "MSU-Alpha-3-private"))
POOL_FILE = PRIVATE / "work" / "gold_2026-11-11" / "research" / "pool_private.csv"
ADDED_FILE = POOL_FILE.with_name("pool_added_private.csv")   # recordings added after the draw, each with the role the owner gave it
ADDED_ROLES = ("frame_rate_tier", "training")                # core game_pool.selection_rule, step "Added after the draw"
STATE_DIR = PRIVATE / "work" / "review_tool" / "msu" / "state"
POSSESSIONS_FILE = PRIVATE / "work" / "review_tool" / "screens" / "data.js"
SCREEN_TAGS_FILE = PRIVATE / "work" / "review_tool" / "screens" / "state" / "msu_screen_tags_2026-10-24.json"
GOLD_V0_FILE = PRIVATE / "work" / "review_tool" / "msu" / "gold_v0_msu_turnovers_2026-10-24.csv"   # column game
CBBD_DIR = PRIVATE / "data" / "licensed" / "cbbd"
MANIFEST_DIR = PRIVATE / "work" / "gold_2026-11-11" / "evidence" / "manifests"
RESULT_FILE = REPO / "results" / "gold_test" / "sampler.json"

LOW_AVAILABILITY = 0.70          # core game_pool.pool.scorebug.low_availability_games
TRANSITION_PROXY_S = 8.0         # GS-TAC-09 sampling: first action within 8 s of game clock
SHORT_POSSESSION_S = 8.0         # GS-STA-04 strata.possession_length
CLUTCH_LAST_S, CLUTCH_MARGIN = 300.0, 5   # last five minutes of regulation or overtime, margin within 5 points
TIME_BLOCKS = {"first_half_early": (0, 600), "first_half_late": (600, 1200),
               "second_half_early": (1200, 2100), "last_five_minutes": (2100, 2400)}
LAYOUT = {"fox": "fox", "fs1": "fox", "fs2": "fox", "btn": "btn", "peacock": "nbc", "nbc": "nbc", "cbs": "cbs",
          "espn": "espn", "espn2": "espn", "b1g+": "b1g_plus"}
AFTER_P1 = "after_detections"   # strata that need detections of a detector that is not the system under test
DENSE_BLOCK_LIVE_S = 300        # one dense identity block: 5 live minutes
DENSE_BLOCKS = {"first_half_early": (0, 600), "first_half_late": (600, 1200), "second_half_early": (1200, 1650),
                "second_half_middle": (1650, 2100), "last_five_minutes": (2100, 2400)}


# ----------------------------------------------------------------------------------------------------- seeded primitives
def u(seed, *parts):
    """Uniform number in [0, 1) that depends only on the seed and the parts."""
    h = hashlib.sha256("|".join([str(seed), *map(str, parts)]).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2 ** 64


def _key(it):
    return f"{it.get('game', '')}|{it['id']}"


def seeded_order(items, seed, scope, key=_key):
    return sorted(items, key=lambda it: (u(seed, scope, key(it)), str(key(it))))


def allocate(total, shares):
    """Whole numbers that sum to total, as close to total x share as possible (largest remainder)."""
    names = list(shares)
    s = float(sum(shares.values()))
    if s <= 0:
        raise ValueError("shares must sum to more than 0")
    raw = {k: total * shares[k] / s for k in names}
    out = {k: int(raw[k] + 1e-9) for k in names}
    rest = int(total) - sum(out.values())
    for k in sorted(names, key=lambda k: (-(raw[k] - out[k]), names.index(k)))[:rest]:
        out[k] += 1
    return out


def cross(total, *dims):
    """Targets for crossed strata: allocate(total) over the product of the share tables. Keys are tuples."""
    return cross_strata(total, *dims)


def cross_strata(total, *dims):
    """Targets for crossed strata: allocate(total) over the product of the share tables. Keys are tuples."""
    shares = {(): 1.0}
    for d in dims:
        shares = {k + (name,): v * w for k, v in shares.items() for name, w in d.items()}
    return allocate(total, shares)


def draw(items, seed, scope, targets, stratum=lambda it: "all", cluster=None, per_cluster=1, gap=None, first=None,
         key=_key, first_p=None):
    """Stratified draw without replacement in the seeded order of the scope.

    targets {stratum: n}; gap = (group_fn, value_fn, min_distance); first(it) marks items that are taken before
    any other (labels that already exist, shared passes); cluster(it) makes the draw a two-stage one.
    -> (picked items, each a copy with stratum, rank and inclusion_probability; report per stratum).

    The inclusion probability that is stored is the one the procedure gives:
      plain     filled / available items of the stratum (a simple random sample; with a gap rule this is the mean
                over the items of the stratum, not exact for each one).
      first     the forced items are a certainty stratum inside their stratum: probability 1 (target / forced when
                the target is smaller than their number); the other items are a simple random sample of the rest,
                q = (filled - forced taken) / (available - forced). The report carries forced and forced_available.
                That is the probability GIVEN which items are forced. When the forced items are themselves a
                probability sample (an earlier draw), first_p(it) gives every item its probability p1 of having been
                in that earlier draw, and the stored value is the probability over both draws: p1 + (1 - p1) x q
                (p1 x forced taken / forced when the target is smaller than the forced items).
      cluster   stage 1 is a simple random sample of the clusters of the stratum (a seeded order of the clusters,
                so a long cluster is no likelier than a short one); stage 2 takes per_cluster items of the cluster
                at random. Probability = clusters filled / clusters available x items taken / items of the cluster.
                targets and the report count clusters. A cluster belongs to one stratum (the pair is the unit).
    """
    if cluster is not None:
        if first is not None:
            raise ValueError("a clustered draw takes no forced items")
        return _draw_two_stage(items, seed, scope, targets, stratum, cluster, per_cluster, gap, key)
    order = seeded_order(items, seed, scope, key)
    if first:
        order = [i for i in order if first(i)] + [i for i in order if not first(i)]
    avail, forced_avail = {}, {}
    for it in order:
        s = stratum(it)
        avail.setdefault(s, set()).add(key(it))
        if first and first(it):
            forced_avail[s] = forced_avail.get(s, 0) + 1
    taken = {s: 0 for s in targets}
    forced_taken = {s: 0 for s in targets}
    kept, picked = {}, []
    for it in order:
        s = stratum(it)
        if s not in taken or taken[s] >= targets[s]:
            continue
        if gap:
            g, v = gap[0](it), gap[1](it)
            if any(abs(v - w) < gap[2] for w in kept.get(g, ())):
                continue
            kept.setdefault(g, []).append(v)
        taken[s] += 1
        row = dict(it, stratum=_name(s), rank=len(picked) + 1)
        if first:
            row["forced"] = bool(first(it))
            forced_taken[s] += row["forced"]
        picked.append(row)
    report = {_name(s): {"target": targets[s], "available": len(avail.get(s, ())), "filled": taken[s]} for s in targets}
    if first:
        for s in targets:
            report[_name(s)].update(forced=forced_taken[s], forced_available=forced_avail.get(s, 0))
    for it in picked:
        r = report[it["stratum"]]
        if not r["available"]:
            p = 0.0
        elif first:
            all_forced = r["forced"] == r["forced_available"]
            q = (r["filled"] - r["forced"]) / (r["available"] - r["forced_available"]) \
                if all_forced and r["available"] > r["forced_available"] else 0.0
            share = r["forced"] / r["forced_available"] if r["forced_available"] else 0.0
            if first_p is not None:
                p1 = first_p(it)
                p = p1 + (1 - p1) * q if all_forced else p1 * share
            else:
                p = share if it["forced"] else q
        else:
            p = r["filled"] / r["available"]
        it["inclusion_probability"] = round(p, 6)
    return picked, report


def _draw_two_stage(items, seed, scope, targets, stratum, cluster, per_cluster, gap, key):
    units = {}
    for it in items:
        units.setdefault((stratum(it), cluster(it)), []).append(it)
    picked, report, kept = [], {}, {}
    for s in targets:
        cs = sorted((c for (x, c) in units if x == s), key=lambda c: (u(seed, scope, "cluster", _name(s), c), str(c)))
        chosen = []
        for c in cs:
            if len(chosen) >= targets[s]:
                break
            take = []
            for it in seeded_order(units[(s, c)], seed, scope, key):
                if len(take) >= per_cluster:
                    break
                if gap:
                    g, v = gap[0](it), gap[1](it)
                    if any(abs(v - w) < gap[2] for w in kept.get(g, ())):
                        continue
                    kept.setdefault(g, []).append(v)
                take.append(it)
            if take:
                chosen.append((take, len(units[(s, c)])))
        report[_name(s)] = {"target": targets[s], "available": len(cs), "filled": len(chosen)}
        for take, size in chosen:
            for it in take:
                picked.append(dict(it, stratum=_name(s), rank=len(picked) + 1, cluster_items=size,
                                   inclusion_probability=round(len(chosen) / len(cs) * len(take) / size, 6)))
    return picked, report


def _instants_a_cluster_can_hold(seconds, min_gap):
    """1 + span // (2 x min_gap): however the earlier instants fall, a further second at least min_gap away is left."""
    ts = [x["t"] for x in seconds]
    return 1 + (max(ts) - min(ts)) // (2 * min_gap)


def clock_capacity(secs, min_gap=10):
    """Per clock situation: (clusters, further instants its clusters can hold at least min_gap s apart)."""
    units = {}
    for x in secs:
        units.setdefault((x["situation"], x["cluster"]), []).append(x)
    out = {}
    for (sit, _), its in units.items():
        n, e = out.get(sit, (0, 0))
        out[sit] = (n + 1, e + _instants_a_cluster_can_hold(its, min_gap) - 1)
    return out


def hand_over(targets, capacity, population):
    """Targets a game can fill. What a stratum cannot hold (its clusters plus its second instants) goes, one instant
    at a time, to the stratum whose labels then carry the largest weight (population share over labels)."""
    cap = {s: sum(capacity.get(s, (0, 0))) for s in targets}
    out = {s: min(n, cap[s]) for s, n in targets.items()}
    moved = {}
    for _ in range(sum(targets.values()) - sum(out.values())):
        room = [s for s in out if out[s] < cap[s]]
        if not room:
            break
        best = max(room, key=lambda s: (population.get(s, 0.0) / max(1, out[s]), s))
        out[best] += 1
        moved[best] = moved.get(best, 0) + 1
    return out, moved


def draw_clock_instants(secs, seed, scope, targets, min_gap=10, key=_key):
    """The clock instants of one game: two stages per situation, with the probability the procedure gives.

    A cluster is a clock run, a stop, a start-or-stop window or a bug return. With a target n and N clusters:
      n <= N  stage 1 is a simple random sample of n clusters (a seeded order of the clusters, so a long run is no
              likelier than a short one); stage 2 is one second of the cluster at random.
              Probability of a second of a cluster with L seconds: (n / N) / L.
      n > N   every cluster gives one second. The n - N further instants go to the longest clusters: each goes to
              the cluster with the largest L x L / (m x (m + 1)), m being the instants it holds so far, which is the
              step that lowers the variance of a share of seconds most. A cluster holds at most
              1 + span // (2 x min_gap) instants, at least min_gap s apart. Which cluster gets how many follows from
              the lengths alone, so the probability of a second is m / L (the mean over the seconds of the cluster).
    -> (picked, report {situation: {target, available, filled, second_instants}}).
    """
    units = {}
    for x in secs:
        units.setdefault((x["situation"], x["cluster"]), []).append(x)
    picked, report = [], {}
    for sit, n in targets.items():
        cs = sorted((c for (x, c) in units if x == sit), key=lambda c: (u(seed, scope, "cluster", sit, c), str(c)))
        N = len(cs)
        n1 = min(n, N)
        m = {c: 1 for c in cs[:n1]}
        size = {c: len(units[(sit, c)]) for c in cs}
        hold = {c: _instants_a_cluster_can_hold(units[(sit, c)], min_gap) for c in cs}
        extra = 0
        for _ in range(max(0, n - N)):
            room = [c for c in cs if m[c] < hold[c]]
            if not room:
                break
            best = max(room, key=lambda c: (size[c] ** 2 / (m[c] * (m[c] + 1)), -cs.index(c)))
            m[best] += 1
            extra += 1
        for c in cs[:n1]:
            its = seeded_order(units[(sit, c)], seed, scope, key)
            got = []
            for x in its:
                if len(got) >= m[c]:
                    break
                if all(abs(x["t"] - g["t"]) >= min_gap for g in got):
                    got.append(x)
            p = round(min(1.0, n1 / N * m[c] / size[c]), 6)
            for j, x in enumerate(got):
                row = dict(x, stratum=sit, rank=len(picked) + 1, cluster_items=size[c], inclusion_probability=p)
                if j:
                    row["second_instant_of_its_run"] = True
                picked.append(row)
        report[sit] = {"target": n, "available": N, "filled": n1 + extra, "second_instants": extra}
    return picked, report


def weight_report(picked):
    """Kish design effect of the stored weights (1 / inclusion probability) of a part, and its forced share."""
    ps = [x.get("inclusion_probability") for x in picked]
    if not ps or any(p is None or p <= 0 for p in ps):
        return {}
    out = {"weighting_design_effect": round(gllib.power.kish_design_effect([1.0 / p for p in ps]), 3)}
    if any("forced" in x for x in picked):
        out["forced_share"] = round(sum(1 for x in picked if x.get("forced")) / len(picked), 3)
    return out


def _name(s):
    return "|".join(map(str, s)) if isinstance(s, tuple) else str(s)


def draw_games(pools, seed, scope, targets, stratum=lambda it: "all", **kw):
    """One draw per game with targets {game: {stratum: n}}. A stratum that a game cannot fill passes its rest to the
    games that still hold items of it (up to three rounds). -> (picked, merged report, filled per game)."""
    targets = {k: dict(t) for k, t in targets.items()}
    for _ in range(3):
        res = {k: draw(pools[k], seed, f"{scope}|{k}", targets[k], stratum=stratum, **kw) for k in pools}
        moved = False
        for s in {s for t in targets.values() for s in t}:
            name = _name(s)
            short = sum(targets[k].get(s, 0) - res[k][1][name]["filled"] for k in pools if s in targets[k])
            spare = {k: res[k][1][name]["available"] - res[k][1][name]["filled"] for k in pools if s in targets[k]}
            spare = {k: v for k, v in spare.items() if v > 0}
            if short <= 0 or not spare:
                continue
            for k in pools:
                if s in targets[k]:
                    targets[k][s] = res[k][1][name]["filled"]
            give = min(short, sum(spare.values()))
            for k, n in allocate(give, {k: float(v) for k, v in spare.items()}).items():
                targets[k][s] += min(n, spare[k])
            moved = True
        if not moved:
            break
    picked, merged, per = [], {}, {}
    for k in pools:
        picked += res[k][0]
        per[k] = len(res[k][0])
        for name, r in res[k][1].items():
            o = merged.setdefault(name, {"target": 0, "available": 0, "filled": 0})
            o["available"] += r["available"]
            o["filled"] += r["filled"]
            for f in ("forced", "forced_available"):
                if f in r:
                    o[f] = o.get(f, 0) + r[f]
    return picked, merged, per


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def manifest_hash(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


# ----------------------------------------------------------------------------------------------------- game selection
def layout_of(network):
    tok = str(network or "").split(";")[0].strip().lower()
    return LAYOUT.get(tok, tok or "unknown")


def select_games(games, seed, low=LOW_AVAILABILITY, n_holdout=5):
    """core game_pool.selection_rule on a list of pool rows -> {roles, codes, checks}.

    A recording that holds items of the frozen gold v0 (gold_v0_items above 0) and got no role of gold-v1 is an
    interim game: it is held out and registered like a coded game, it is coded after them, and no part of gold-v1
    draws from it. Every recording left after that is a development game and carries no gold item of any version.
    The development games are split once, by game: n_holdout holdout games (in the seeded order: the first home,
    the first away and the first neutral game, then games of a venue not yet among them until three venues are in,
    then the order as it comes) and the training games (the rest). Bake-off pass marks are judged on the holdout
    games.

    A pool row: key, group (b1g_plus_2025_26 | b1g_plus_2026_27 | exhibition_2026_27 | tournament_replays_2025_26),
    season, season_index (place by date inside its group), site, venue, network, clock_availability (None = no clock
    map), possessions_cut, screen_tags, jersey_pairing (None = not recorded), gold_v0_items (items of the frozen
    gold v0 that lie on the recording; 0 or absent = none).

    A recording added after the draw (pack 0.1.2) carries assigned_role, the role the owner gave it: frame_rate_tier
    (held out) or training (a training game of the development pool). It takes part in no seeded step, so every
    recording of the draw keeps its role and its code; the added recordings are coded after them, in the order they
    were added (added_order). same_game_as names the pool recording that shows the same game, if there is one: a
    second recording of a game is held out exactly when the game is, so it can never be a training game of a
    held-out game, and it adds no game to the D19 register.
    """
    by_key = {g["key"]: g for g in games}
    added = sorted((g for g in games if g.get("assigned_role")), key=lambda g: (g.get("added_order", 0), g["key"]))
    games = [g for g in games if not g.get("assigned_role")]
    g25 = [g for g in games if g["group"] == "b1g_plus_2025_26"]
    third = {g["key"]: min(2, g["season_index"] * 3 // max(1, len(g25))) for g in g25}
    tagged = max(games, key=lambda g: (g.get("screen_tags") or 0, g["key"]), default=None)
    tagged = tagged if tagged and (tagged.get("screen_tags") or 0) > 0 else None
    ok = lambda g: (g.get("possessions_cut") or 0) > 0 and (g.get("clock_availability") or 0) >= low  # noqa: E731
    frame = [g for g in g25 if ok(g) and g is not tagged]

    def triples(drop):
        out = []
        for h in (g for g in frame if g["site"] == "home"):
            for a in (g for g in frame if g["site"] == "away"):
                for n in (g for g in frame if g["site"] == "neutral"):
                    t = (h, a, n)
                    if len({g["venue"] for g in t}) < 3:
                        continue
                    if "season_third" not in drop and len({third[g["key"]] for g in t}) < 3:
                        continue
                    if "network" not in drop and len({layout_of(g["network"]) for g in t}) < 3:
                        continue
                    pairs = [g.get("jersey_pairing") for g in t]
                    if "jersey_pairing" not in drop and all(pairs) and len(set(pairs)) < 3:
                        continue
                    out.append(t)
        return out

    dropped, cands = [], triples([])
    for cond in ("season_third", "network", "jersey_pairing"):
        if cands:
            break
        dropped.append(cond)
        cands = triples(dropped)
    if not cands:
        raise ValueError("no core triple: the pool has no home, away and neutral game at three venues")
    core = min(cands, key=lambda t: (u(seed, "core", *sorted(g["key"] for g in t)), sorted(g["key"] for g in t)))
    core = seeded_order(list(core), seed, "core-code", key=lambda g: g["key"])
    chosen = {g["key"] for g in core}

    replays = seeded_order([g for g in games if g["group"] == "tournament_replays_2025_26"], seed, "hold",
                           key=lambda g: g["key"])
    hold, source_tier = replays[:1], replays[1:2]
    chosen |= {g["key"] for g in hold + source_tier}

    extra = [tagged] if tagged and tagged["key"] not in chosen else []
    chosen |= {g["key"] for g in extra}
    g26 = seeded_order([g for g in games if g["group"] == "b1g_plus_2026_27" and (g.get("possessions_cut") or 0) > 0
                        and g["key"] not in chosen], seed, "extra-2026-27", key=lambda g: g["key"])
    extra += g26[:1]
    chosen |= {g["key"] for g in extra}

    def novelty(g, picked):
        return (g["venue"] not in {p["venue"] for p in picked}) + \
               (layout_of(g["network"]) not in {layout_of(p["network"]) for p in picked})

    while len(extra) < 3:
        rest = [g for g in g25 if ok(g) and g["key"] not in chosen]
        if not rest:
            break
        picked = core + extra
        g = min(rest, key=lambda g: (-novelty(g, picked), u(seed, "extra", g["key"]), g["key"]))
        extra.append(g)
        chosen.add(g["key"])

    with_map = [g for g in games if g.get("clock_availability") is not None and g["key"] not in chosen
                and g["group"] != "tournament_replays_2025_26"]
    light = seeded_order([g for g in with_map if g["clock_availability"] < low], seed, "light-low",
                         key=lambda g: g["key"])[:2]
    chosen |= {g["key"] for g in light}
    n_low = len(light)
    while len(light) < 9:
        rest = [g for g in with_map if g["key"] not in chosen and g["clock_availability"] >= low]
        if not rest:
            break
        count = {}
        for p in core + extra + light:
            count[layout_of(p["network"])] = count.get(layout_of(p["network"]), 0) + 1
        g = min(rest, key=lambda g: (count.get(layout_of(g["network"]), 0), u(seed, "light", g["key"]), g["key"]))
        light.append(g)
        chosen.add(g["key"])

    # gold v0 (R-VA-17) is frozen gold: a recording that holds any of its items is never a development game
    with_v0 = [g for g in games if (g.get("gold_v0_items") or 0) > 0]
    interim = seeded_order([g for g in with_v0 if g["key"] not in chosen], seed, "interim", key=lambda g: g["key"])
    chosen |= {g["key"] for g in interim}

    dev_pool = seeded_order([g for g in games if g["key"] not in chosen], seed, "development",
                            key=lambda g: g["key"])
    dev_holdout = []
    for site in ("home", "away", "neutral"):
        g = next((g for g in dev_pool if g["site"] == site and g not in dev_holdout), None)
        if g is not None and len(dev_holdout) < n_holdout:
            dev_holdout.append(g)
    for g in dev_pool:
        if len(dev_holdout) >= n_holdout or len({h["venue"] for h in dev_holdout}) >= 3:
            break
        if g not in dev_holdout and g["venue"] not in {h["venue"] for h in dev_holdout}:
            dev_holdout.append(g)
    dev_holdout += [g for g in dev_pool if g not in dev_holdout][:max(0, n_holdout - len(dev_holdout))]
    development = dev_holdout + [g for g in dev_pool if g not in dev_holdout]
    dev_keys = {g["key"] for g in development}

    roles = {"core": core, "hold": hold, "extra": extra, "light": light, "source_tier": source_tier,
             "interim": interim, "development": development}
    codes, n = {}, 0
    for role in ("core", "hold", "extra", "light", "source_tier", "interim", "development"):
        for g in roles[role]:
            n += 1
            codes[g["key"]] = f"G{n:02d}"

    # recordings added after the draw: the owner gave each its role; they are coded after every drawn recording
    coded = core + hold + source_tier + extra + light
    drawn_held = {g["key"] for g in coded + interim}
    rate_tier, train_added, second = [], [], {}
    for g in added:
        same = g.get("same_game_as")
        if g["assigned_role"] not in ADDED_ROLES:
            raise ValueError(f"an added recording has the role {g['assigned_role']!r}: it must be one of {ADDED_ROLES}")
        if same and same not in codes:
            raise ValueError("an added recording names a game (same_game_as) that is not a recording of the draw")
        if g["assigned_role"] == "training" and same in drawn_held:
            raise ValueError(f"an added recording shows the held-out game {codes[same]}: it cannot be a training game")
        if g["assigned_role"] == "training" and same in {h["key"] for h in dev_holdout}:
            raise ValueError(f"an added recording shows the holdout game {codes[same]} of the development pool: "
                             f"it cannot be a training game")
        if g["assigned_role"] == "frame_rate_tier" and same and same not in drawn_held:
            raise ValueError(f"an added recording is held out but shows the development game {codes[same]}: "
                             f"a game is held out or it is not, whichever recording shows it")
        (rate_tier if g["assigned_role"] == "frame_rate_tier" else train_added).append(g)
        if same:
            second[g["key"]] = same
        n += 1
        codes[g["key"]] = f"G{n:02d}"
    roles["frame_rate_tier"] = rate_tier
    development = development + train_added
    roles["development"] = development
    dev_keys = {g["key"] for g in development}

    # D19: per season, registered gold games against the games with footage. The register is every recording that
    # carries a gold item of any version: the coded games of gold-v1 (the single-item parts draw from them only)
    # and the interim games of gold v0.
    # A second recording of a game (same_game_as) is in the register but is no new game: D19 counts games.
    single_item = []
    registered = coded + interim + rate_tier
    d19, held_out = {}, []
    for season in sorted({g["season"] for g in games + added}):
        footage = [g for g in games + added if g["season"] == season and g["key"] not in second]
        reg = [g for g in registered if g["season"] == season and g["key"] not in second]
        spare = seeded_order([g for g in footage if g["key"] not in chosen and g["key"] not in dev_keys
                              and g not in registered], seed, "d19", key=lambda g: g["key"])
        more = 0
        while reg and (len(reg) + more) / len(footage) < 0.20 and more < len(spare):
            held_out.append(spare[more])
            more += 1
        d19[season] = {"footage": len(footage), "registered": len(reg), "held_out_unlabelled": more,
                       "coded": sum(g["season"] == season for g in coded),
                       "interim": sum(g["season"] == season for g in interim),
                       "development": sum(g["season"] == season for g in development),
                       "second_recordings": sum(by_key[k]["season"] == season for k in second),
                       "share": round((len(reg) + more) / len(footage), 3)}
    five = core + extra[:2]
    checks = {
        "core_triples_meeting_the_rule": len(cands),
        "conditions_dropped": dropped,
        "jersey_pairing": "recorded" if all(g.get("jersey_pairing") for g in core) else
                          "not recorded: verified by the kit labels of GS-VIS-03 before the list is registered",
        "core_sites": sorted(g["site"] for g in core),
        "core_venues_distinct": len({g["venue"] for g in core}),
        "core_layouts_distinct": len({layout_of(g["network"]) for g in core}),
        "core_season_thirds_distinct": len({third[g["key"]] for g in core}),
        "layouts_in_clock_games": len({layout_of(g["network"]) for g in core + light}),
        "layouts_in_pool_with_clock_map": len({layout_of(g["network"]) for g in games
                                               if g.get("clock_availability") is not None}),
        "light_low_availability": n_low,
        "screen_tag_game_is_first_extra": bool(tagged and extra and extra[0] is tagged),
        "home_games_among_the_five_tactics_games": sum(g["site"] == "home" for g in five),
        "d19_register": d19,
        "development_sites": sorted(g["site"] for g in development),
        "development_training": len(development) - len(dev_holdout),
        "development_training_added_after_the_draw": len(train_added),
        "development_holdout": len(dev_holdout),
        "development_holdout_sites": sorted(g["site"] for g in dev_holdout),
        "development_holdout_venues_distinct": len({g["venue"] for g in dev_holdout}),
        "recordings_held_out": len(registered),
        "games_held_out": len(registered) - sum(k in second for k in (g["key"] for g in registered)),
        "recordings_added_after_the_draw": len(added),
        "held_out_added_after_the_draw": len(rate_tier),
        "second_recordings_of_a_held_out_game": {codes[k]: codes[v] for k, v in second.items() if v in drawn_held},
        "coded_gold_games": len(coded),
        "interim_games": len(interim),
        "gold_v0_games": len(with_v0),
        "gold_v0_games_with_a_gold_v1_role": len(with_v0) - len(interim),
        "gold_v0_games_in_the_development_pool": sum(g["key"] in dev_keys for g in with_v0),
        "recordings_with_single_gold_items_only": len(single_item),
    }
    return {"roles": {r: [g["key"] for g in gs] for r, gs in roles.items()}, "codes": codes,
            "development_holdout": [g["key"] for g in dev_holdout],
            "development_training": [g["key"] for g in development if g not in dev_holdout],
            "held_out_unlabelled": [g["key"] for g in held_out], "checks": checks,
            "single_item": [g["key"] for g in single_item], "held_out": [g["key"] for g in registered],
            "coded": [g["key"] for g in coded], "gold_v0": [g["key"] for g in with_v0],
            "added": [g["key"] for g in added], "same_game": dict(second),
            "by_key": {k: by_key[k] for k in codes}}


# ----------------------------------------------------------------------------------------------------- normalisation
def gtime(period, sec):
    """Elapsed game seconds at (period, seconds remaining). Halves of 1,200 s, overtimes of 300 s."""
    return (period - 1) * 1200 + 1200 - sec if period <= 2 else 2400 + (period - 3) * 300 + 300 - sec


def time_block(G):
    for name, (a, b) in TIME_BLOCKS.items():
        if a <= G < b:
            return name
    return "last_five_minutes"   # overtime rides with the last five minutes


def clock_structure(samples):
    """1 fps clock map [[t, period, rem, G, total], ...] -> per-second situations, starts, stops, hidden stretches.

    Situations follow GS-STA-01: after_bug_return (within 3 s after a hidden stretch), start_stop_window (within 1 s of
    a start or a stop), last_minute_tenths (running, under 60 s), stopped, running_whole_seconds.
    """
    S = sorted(samples, key=lambda s: s[0])
    n = len(S)
    step = [None] * n   # relation to the next sample: run, still, hidden, other
    for i in range(n - 1):
        a, b = S[i], S[i + 1]
        if b[0] - a[0] != 1 or a[1] != b[1]:
            step[i] = "hidden" if a[1] == b[1] else "period"
        else:
            d = b[3] - a[3]
            step[i] = "run" if 0.5 <= d <= 1.5 else "still" if d == 0 else "other"
    secs, starts, stops, stop_spans, hidden, ran_hidden = [], [], [], [], [], []
    run_id = stop_id = stretch = 0
    stretch_t0 = S[0][0] if S else 0
    trans = []
    for i, (t, per, rem, G, _total) in enumerate(S):
        prev, nxt = (step[i - 1] if i else None), (step[i] if i < n - 1 else None)
        if prev in ("hidden", "period", None) and i:
            stretch += 1
            stretch_t0 = t
        running = "run" in (prev, nxt)
        still = not running and "still" in (prev, nxt)
        if running and prev != "run":
            run_id += 1
        if still and prev != "still":
            stop_id += 1
        if prev == "still" and nxt == "run":
            starts.append({"id": f"start@{t}", "t": t, "period": per, "rem": rem, "G": G})
            trans.append(t)
        if prev == "run" and nxt == "still":
            stops.append({"id": f"stop@{t}", "t": t, "period": per, "rem": rem, "G": G})
            trans.append(t)
        if still:
            if stop_spans and stop_spans[-1]["stop"] == stop_id:
                stop_spans[-1]["t1"] = t
            else:
                stop_spans.append({"stop": stop_id, "id": f"deadball@{t}", "t0": t, "t1": t, "period": per, "rem": rem,
                                   "G": G})
        secs.append({"id": f"sec@{t}", "t": t, "period": per, "rem": rem, "G": G, "running": running, "still": still,
                     "run": run_id if running else None, "stop": stop_id if still else None,
                     "stretch": stretch, "since_return": t - stretch_t0 if stretch else None})
        if nxt == "hidden":
            b = S[i + 1]
            dt, dG = b[0] - t, b[3] - G
            pin = "ran" if abs(dG - dt) <= 1 else "stood" if dG == 0 else None
            hidden.append({"t0": t, "t1": b[0], "length": dt - 1, "period": per, "pinned": pin, "dG": dG})
            if pin == "ran":   # the clock ran behind the hidden bug: these seconds are live play for the still draws
                ran_hidden += [{"id": f"sec@{t + a}", "t": t + a, "period": per, "G": G + a, "rem": rem - a,
                                "running": True, "bug_hidden": True} for a in range(1, dt)]
    tset = sorted(trans)
    for s in secs:
        j = bisect.bisect_left(tset, s["t"] - 1)
        near = j < len(tset) and tset[j] <= s["t"] + 1
        if s["since_return"] is not None and s["since_return"] < 3:
            s["situation"], s["cluster"] = "after_bug_return", f"ret{s['stretch']}"
        elif near:
            s["situation"], s["cluster"] = "start_stop_window", f"tr{tset[j]}"
        elif s["running"] and s["rem"] < 60:
            s["situation"], s["cluster"] = "last_minute_tenths", f"run{s['run']}"
        elif s["running"]:
            s["situation"], s["cluster"] = "running_whole_seconds", f"run{s['run']}"
        elif s["still"]:
            s["situation"], s["cluster"] = "stopped", f"stop{s['stop']}"
        else:   # a lone reading between two hidden stretches: neither running nor standing can be told
            s["situation"], s["cluster"] = "isolated", f"iso{s['t']}"
    return {"seconds": secs, "ran_hidden": ran_hidden, "starts": starts, "stops": stops, "stop_spans": stop_spans, "hidden": hidden,
            "runs": run_id, "Gs": [s[3] for s in S], "ts": [s[0] for s in S]}


def locate(cs, G):
    """Video second of elapsed game time G on a clock structure -> (t, bug read within 2 s)."""
    Gs, ts = cs["Gs"], cs["ts"]
    if not Gs:
        return None, False
    i = bisect.bisect_left(Gs, G)
    if i >= len(Gs):
        return ts[-1], False
    if Gs[i] - G <= 1 or i == 0:
        return ts[i], Gs[i] - G <= 2
    t = min(ts[i], ts[i - 1] + (G - Gs[i - 1]))
    return int(round(t)), min(t - ts[i - 1], ts[i] - t) <= 2


SHOT_TYPES = {"JumpShot": "jump_shot", "LayUpShot": "layup", "DunkShot": "dunk", "TipShot": "tip"}
EVENT_TYPES = {"Defensive Rebound": "rebound", "Offensive Rebound": "rebound", "Dead Ball Rebound": "dead_ball_rebound",
               "PersonalFoul": "foul", "Technical Foul": "technical", "Lost Ball Turnover": "turnover",
               "Steal": "steal", "Block Shot": "block", "OfficialTVTimeOut": "timeout", "ShortTimeOut": "timeout",
               "RegularTimeOut": "timeout", "Substitution": "substitution", "Jumpball": "jumpball",
               "End Period": "period_end", "End Game": "period_end"}


def _epoch(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def normalise_plays(plays, msu_is_home):
    """Licensed play-by-play rows -> plain events (no names, no text)."""
    out = []
    for i, p in enumerate(plays):
        pt = p.get("playType") or ""
        e = {"id": f"e{i:04d}", "period": p["period"], "sec": p["secondsRemaining"],
             "G": gtime(p["period"], p["secondsRemaining"]),
             "team": None if p.get("isHomeTeam") is None else "msu" if p["isHomeTeam"] == msu_is_home else "opponent",
             "home": p.get("isHomeTeam"), "margin": (p.get("homeScore") or 0) - (p.get("awayScore") or 0),
             "wall": _epoch(p.get("wallclock"))}
        if not msu_is_home:
            e["margin"] = -e["margin"]
        if pt in SHOT_TYPES:
            si = p.get("shotInfo") or {}
            loc = si.get("location") or {}
            e.update(type="made_field_goal" if p.get("scoringPlay") else "missed_field_goal", shot=SHOT_TYPES[pt],
                     points=p.get("scoreValue") or 0, range=si.get("range"),
                     located=loc.get("x") is not None and loc.get("y") is not None,
                     shooter=(si.get("shooter") or {}).get("id"))
        elif pt == "MadeFreeThrow":
            e.update(type="free_throw", made=bool(p.get("scoringPlay")))
        elif pt in EVENT_TYPES:
            e.update(type=EVENT_TYPES[pt], sub="offensive" if pt.startswith("Offensive") else
                     "defensive" if pt.startswith("Defensive") else "media" if pt == "OfficialTVTimeOut" else None)
        else:
            e.update(type="other")
        out.append(e)
    return out


def normalise_possessions(poss, events=None):
    """Possessions of the play-by-play cut -> plain rows with the strata the play-by-play can give.

    start_after: make | miss | live_turnover | dead_ball | period_start (from the possession before it).
    tempo: transition_proxy when it follows a miss or a live turnover and its first logged action comes within 8 s.
    start: the proposal for his tool's start type - trans | dead_ball_restart (blob or slob, he keys which) | live.
    kind: scramble when the possession holds an offensive rebound, a block, a steal or a jump ball.
    """
    timeouts = sorted(e["G"] for e in (events or []) if e["type"] == "timeout")
    steals = sorted((e["G"], e["team"]) for e in (events or []) if e["type"] == "steal")
    out, prev = [], None
    for p in sorted(poss, key=lambda p: p["n"]):
        lines = p.get("lines") or []
        text = " ".join(str(ln[3]) for ln in lines)

        def line_G(ln):
            mm, ss = str(ln[1]).split(":")
            return gtime(ln[0], int(mm) * 60 + float(ss))
        first_G = line_G(lines[0]) if lines else p["start_G"]
        if prev is None or prev["period"] != p["period"]:
            after = "period_start"
        elif prev["result"] in ("2", "3") or (prev["result"] == "FT" and "last missed" not in prev["detail"]):
            after = "make"
        elif prev["result"] in ("miss", "FT"):
            after = "miss" if "defensive rebound" in prev["detail"] or prev["result"] == "FT" else "dead_ball"
        elif prev["result"] == "TO":
            offense = "msu" if p.get("msu") else "opponent"
            i = bisect.bisect_left(steals, (p["start_G"] - 1.5, ""))
            by_row = any(t == offense for g, t in steals[i:i + 4] if g <= p["start_G"] + 1.5)
            after = "live_turnover" if prev["_steal"] or by_row else "dead_ball"
        else:
            after = "dead_ball"
        tempo = "transition_proxy" if after in ("miss", "live_turnover") and first_G - p["start_G"] <= TRANSITION_PROXY_S \
            else "half_court_proxy"
        j = bisect.bisect_left(timeouts, (prev["_last_G"] if prev else p["start_G"]) - 0.5)
        after_timeout = j < len(timeouts) and timeouts[j] <= first_G
        msu_first = str(p.get("score_start", "0-0")).split("-")
        steal = " Steal" in text
        row = {"id": p["id"], "n": p["n"], "period": p["period"], "start_G": p["start_G"], "end_G": p["end_G"],
               "start_v": p.get("start_v"), "end_v": p.get("end_v"), "offense": "msu" if p.get("msu") else "opponent",
               "result": p["result"], "start_after": after, "tempo": tempo, "after_timeout": bool(after_timeout),
               "start": "trans" if tempo == "transition_proxy" else "dead_ball_restart"
               if after == "dead_ball" or after_timeout else "live",
               "kind": "scramble" if (p.get("oreb") or 0) > 0 or steal or " Block" in text or "Jump" in text else "plain",
               "length": "under_8_s" if p["end_G"] - p["start_G"] < SHORT_POSSESSION_S else "from_8_s",
               "aligned": p.get("conf") != "none" and p.get("start_v") is not None,
               "first_G": first_G, "ft": bool(p.get("ft")), "score_start": "-".join(msu_first)}
        try:
            a, b = (int(x) for x in msu_first[:2])
            row["clutch"] = p["period"] >= 2 and (p["start_G"] >= 2400 - CLUTCH_LAST_S) and abs(a - b) <= CLUTCH_MARGIN
        except (ValueError, TypeError):
            row["clutch"] = False
        out.append(row)
        prev = {"period": p["period"], "result": p["result"], "detail": p.get("detail") or "", "_steal": steal,
                "_last_G": line_G(lines[-1]) if lines else p["end_G"]}
    return out


def sub_windows(events):
    """Dead balls with at least one substitution row -> windows with the kind of dead ball and the players changed."""
    groups = {}
    for e in events:
        groups.setdefault((e["period"], e["sec"]), []).append(e)
    out = []
    for (per, sec), es in sorted(groups.items(), key=lambda kv: gtime(*kv[0])):
        n = sum(e["type"] == "substitution" for e in es)
        if not n:
            continue
        changed = (n + 1) // 2
        kind = "timeout" if any(e["type"] == "timeout" for e in es) else \
            "free_throws" if any(e["type"] == "free_throw" for e in es) else "other_dead_ball"
        out.append({"id": f"sub@{per}:{sec}", "period": per, "sec": sec, "G": gtime(per, sec), "dead_ball": kind,
                    "players_changed": "one" if changed <= 1 else "two" if changed == 2 else "three_or_more"})
    return out


def ft_trips(events):
    groups = {}
    for e in events:
        if e["type"] == "free_throw":
            groups.setdefault((e["period"], e["sec"], e["team"]), []).append(e)
    return [{"id": f"ft@{per}:{sec}:{team}", "period": per, "sec": sec, "G": gtime(per, sec), "team": team,
             "attempts": len(es), "made": sum(e["made"] for e in es)}
            for (per, sec, team), es in sorted(groups.items(), key=lambda kv: (gtime(kv[0][0], kv[0][1]), str(kv[0][2])))]


def call_items(events):
    """Fouls and violations with the call kind the play-by-play can propose (he keys the real one)."""
    at = {}
    for e in events:
        at.setdefault((e["period"], e["sec"]), []).append(e)
    out = []
    for e in events:
        same = at[(e["period"], e["sec"])]
        if e["type"] == "foul":
            if any(x["type"] == "turnover" and x["team"] == e["team"] for x in same):
                kind = "offensive_foul"
            elif any(x["type"] == "free_throw" and x["team"] != e["team"] for x in same):
                kind = "shooting_foul"
            else:
                kind = "personal_foul_no_shots"
        elif e["type"] == "turnover" and not any(x["type"] in ("steal", "foul") for x in same):
            kind = "violation"
        else:
            continue
        out.append(dict(e, call_kind=kind))
    return out


# ----------------------------------------------------------------------------------------------------- the plan
def plan_numbers(sets):
    """The counts and shares the draws need, read from the set records (so a record change moves the sampler)."""
    def part(key, name):
        return next(p["labels"] for p in sets[key]["n"]["parts"] if p["name"] == name)

    def strata(key, dim):
        return dict(sets[key]["strata"][dim])

    def work(key, name):
        return next(w["items"] for w in sets[key]["work"] if w["name"] == name)
    return {"part": part, "strata": strata, "work": work}


def _per_game(total, codes, available=None):
    """Equal counts per game. With available {game: n}, a game that is short passes its rest on to the others."""
    tg = allocate(total, {c: 1.0 for c in codes})
    if available:
        for _ in range(len(tg)):
            over = sum(max(0, tg[c] - available[c]) for c in tg)
            room = [c for c in tg if tg[c] < available[c]]
            if not over or not room:
                break
            tg = {c: min(tg[c], available[c]) for c in tg}
            for c, n in allocate(over, {c: 1.0 for c in room}).items():
                tg[c] += n
        tg = {c: min(tg[c], available[c]) for c in tg}
    return tg


def _add(report, set_id, part, target, picked=None, strata=None, per_game=None, status="drawn", note=None, census=None,
         unit="items", games=None, part_of=None):
    """One row of the report. games = the recordings the items of the row lie on, for a row that has no manifest of
    its own (a census of single items, a row that rides on the items of another set); build() turns them into
    game_codes. part_of = the part of the record this row is one piece of, when the sampler draws it in several rows."""
    row = {"set": set_id, "part": part, "unit": unit, "status": status, "target": target}
    if part_of:
        row["part_of"] = part_of
    if games is not None:
        row["_game_keys"] = sorted(set(games))
    elif picked:
        row["_game_keys"] = sorted({it["game"] for it in picked if isinstance(it, dict) and it.get("game")})
    if picked is not None:
        row["filled"] = len(picked)
        row["short"] = max(0, (target or 0) - len(picked))
        row.update(weight_report(picked))
    if census is not None:
        row.update(filled=sum(census), short=max(0, (target or 0) - sum(census)),
                   per_game={"min": min(census), "median": statistics.median(census), "max": max(census)} if census else {})
    if strata:
        row["strata"] = strata
    if per_game:
        row["per_game"] = per_game
    if note:
        row["note"] = note
    report.append(row)
    return row


def _planned(rep, want):
    """Write the planned target of each stratum (before any hand-over between games) into a merged report."""
    for k, t in want.items():
        for s, n in t.items():
            rep[_name(s)]["target"] += n


def _merge(reports):
    out = {}
    for rep in reports:
        for s, r in rep.items():
            o = out.setdefault(s, {"target": 0, "available": 0, "filled": 0})
            for k in ("target", "available", "filled"):
                o[k] += r[k]
            for k in ("second_instants", "forced", "forced_available"):
                if k in r:
                    o[k] = o.get(k, 0) + r[k]
    return out


def _slim(it, code, keys=()):
    out = {"game": it.get("game"), "code": code, "id": it["id"], "stratum": it.get("stratum"),
           "inclusion_probability": it.get("inclusion_probability"), "rank": it.get("rank")}
    for k in ("t", "t0", "t1", "period", "sec", "rem", "G", "start_v", "end_v", "bug_read", "forced", "cluster_items",
              "second_instant_of_its_run", *keys):
        if it.get(k) is not None:
            out[k] = it[k]
    return out


def build(pool, detail, core, sets, seed=None):
    """pool: list of pool rows; detail(key) -> {clock, possessions, events, duration_s} (any may be None).

    -> {selection, manifests {set id: {part: [items]}}, report [rows], measured {name: aggregate}}.
    """
    seed = seed or core["game_pool"]["selection_rule"]["seed"]["value"]
    sel = select_games(pool, seed, n_holdout=core["game_pool"]["roles"]["development"]["holdout"])
    code = sel["codes"]
    role = sel["roles"]
    N = plan_numbers(sets)
    part, strata, work = N["part"], N["strata"], N["work"]
    report, manifests, measured = [], {}, {}

    D = {}

    def det(key):
        if key not in D:
            d = dict(detail(key) or {})
            d["cs"] = clock_structure(d["clock"]) if d.get("clock") else None
            ev = d.get("events") or []
            if d["cs"]:
                for e in ev:
                    e["t"], e["bug_read"] = locate(d["cs"], e["G"])
            for x in (d.get("possessions") or []) + ev:
                x["game"] = key
            D[key] = d
        return D[key]

    def put(set_id, name, items, keys=()):
        manifests.setdefault(set_id, {})[name] = [_slim(it, code[it["game"]], keys) for it in items]

    def med(name, values, assumed=None, unit="per game"):
        values = [v for v in values if v is not None]
        if values:
            measured[name] = {"median": round(statistics.median(values), 3), "min": round(min(values), 3),
                              "max": round(max(values), 3),
                              "games": len(values), "unit": unit, "assumed_in_the_records": assumed}

    core_k, extra_k, light_k = role["core"], role["extra"], role["light"]
    tier_k, hold_k = role["source_tier"], role["hold"]
    five = core_k + extra_k[:2]
    six = core_k + extra_k
    timing = core_k + tier_k
    seven = six + tier_k
    no_state = [code[k] for k in seven if not det(k).get("clock")]

    def with_state(keys, what):
        return [k for k in keys if det(k).get(what)]

    # ------------------------------------------------------------------ state: GS-STA-01 clock
    clock_games = with_state(core_k + light_k, "cs")
    sit_shares = strata("game_clock_scorebug", "clock_situation")
    per_game = _per_game(part("game_clock_scorebug", "visible_instants"), clock_games)
    picked_all, reps, pg, handed = [], [], {}, {}
    seen = {}
    for k in clock_games:
        for s in det(k)["cs"]["seconds"]:
            seen[s["situation"]] = seen.get(s["situation"], 0) + 1
    tot = sum(v for s, v in seen.items() if s in sit_shares)
    pop_share = {s: seen.get(s, 0) / max(1, tot) for s in sit_shares}
    min_gap = 10   # seconds between two instants of one run (the record: "at least 10 s apart")
    for k in clock_games:
        secs = [dict(s, game=k) for s in det(k)["cs"]["seconds"] if s["situation"] in sit_shares]
        tg, moved = hand_over(allocate(per_game[k], sit_shares), clock_capacity(secs, min_gap), pop_share)
        for x, n in moved.items():
            handed[x] = handed.get(x, 0) + n
        got, rep = draw_clock_instants(secs, seed, f"clock|{k}", tg, min_gap)
        picked_all += got
        reps.append(rep)
        pg[code[k]] = len(got)
    put("GS-STA-01", "visible_instants", picked_all)
    second = sum(1 for x in picked_all if x.get("second_instant_of_its_run"))
    _add(report, "GS-STA-01", "visible_instants", part("game_clock_scorebug", "visible_instants"), picked_all,
         _merge(reps), pg, unit="instants",
         note=f"two stages per game and situation: a simple random sample of the clock runs, stops, start-or-stop windows "
              f"and bug returns, then one second of each at random; where a game has fewer of them than its count, a "
              f"simple random sample of those that span 20 s or more gives a second instant at least {min_gap} s from the "
              f"first ({second} in all); what a situation still cannot hold is handed to the situations whose labels "
              f"carry the largest weight: {handed}. Every instant stores the probability this procedure gives it")
    pop = {s: round(v, 4) for s, v in pop_share.items()}
    assumed = (sets["game_clock_scorebug"]["statistic"].get("weighting") or {})
    drawn = {}
    for x in picked_all:
        drawn[x["situation"]] = drawn.get(x["situation"], 0) + 1
    n_all = max(1, len(picked_all))
    w_strata = sum(pop[s] ** 2 / (drawn.get(s, 0) / n_all) for s in sit_shares if drawn.get(s))
    w_all = gllib.power.kish_design_effect([1.0 / x["inclusion_probability"] for x in picked_all]) if picked_all else 1.0
    icc_run = sets["game_clock_scorebug"]["statistic"]["icc"]["value"]
    n_eff = gllib.power.effective_n_weighted([1.0 / x["inclusion_probability"] for x in picked_all],
                                             [(x["game"], x["situation"], x["cluster"]) for x in picked_all], icc_run) \
        if picked_all else 0.0
    d_run = len(picked_all) / (w_all * n_eff) if n_eff else 1.0
    lens = sorted(x["cluster_items"] for x in picked_all)
    measured["clock situations of the visible in-period seconds"] = {
        "measured_share": pop, "assumed_share": assumed.get("population"),
        "share_in_the_draw": {s: round(drawn.get(s, 0) / n_all, 4) for s in sit_shares},
        "weighting_design_effect_of_the_planned_shares": round(sum(pop[s] ** 2 / sit_shares[s] for s in sit_shares), 3),
        "weighting_design_effect_of_the_situation_shares_in_the_draw": round(w_strata, 3),
        "weighting_design_effect_of_the_draw": round(w_all, 3),
        "what_the_weights_are": "1 / inclusion probability of each instant: it stands for the seconds of its run and for "
                                "the runs of its game and situation that were not drawn. The gate number is a share of "
                                "seconds, so an instant of a long run weighs more than one of a short run",
        "seconds_per_cluster_of_a_drawn_instant": {"median": lens[len(lens) // 2] if lens else None,
                                                   "p90": lens[int(0.9 * (len(lens) - 1))] if lens else None,
                                                   "max": lens[-1] if lens else None},
        "design_effect_of_several_instants_in_one_run": round(d_run, 3),
        "effective_instants_of_the_draw": int(n_eff),
        "effective_instants_formula": "power.effective_n_weighted(weights, runs, icc_same_clock_run): sum(w) ** 2 / "
                                      "(sum(w ** 2) + icc x sum over runs of (sum(w) ** 2 - sum(w ** 2)))",
        "tolerance_the_draw_supports_at_0.995": gllib.power.tolerance_supported(int(n_eff), 0.995) if n_eff >= 1 else None,
        "weighting_design_effect_in_the_record": assumed.get("design_effect"),
        "lone_readings_left_out": seen.get("isolated", 0)}
    runs_total = sum(det(k)["cs"]["runs"] for k in clock_games)
    measured["clock runs against the visible instants asked"] = {
        "runs_on_the_clock_games": runs_total, "instants_asked": part("game_clock_scorebug", "visible_instants"),
        "instants_filled": len(picked_all), "second_instants_of_a_run": second,
        "last_minute_runs": len({(x["game"], x["cluster"]) for k in clock_games for x in
                                 [dict(s, game=k) for s in det(k)["cs"]["seconds"]] if x["situation"] == "last_minute_tenths"})}
    med("clock runs", [det(k)["cs"]["runs"] for k in clock_games], 200)
    med("clock stops", [len(det(k)["cs"]["stop_spans"]) for k in clock_games], 100)
    med("clock starts seen on the bug", [len(det(k)["cs"]["starts"]) for k in clock_games])

    core_s = with_state(core_k, "cs")
    for name, per, source in (("clock_starts", part("game_clock_scorebug", "clock_starts"), "starts"),):
        tg = _per_game(per, core_s, {k: len(det(k)["cs"][source]) for k in core_s})
        got, reps, pg = [], [], {}
        for k in core_s:
            g, rep = draw([dict(s, game=k) for s in det(k)["cs"][source]], seed, f"{name}|{k}", {"all": tg[k]})
            got += g
            reps.append(rep)
            pg[code[k]] = len(g)
        put("GS-STA-01", name, got)
        _add(report, "GS-STA-01", name, per, got, _merge(reps), pg, unit="events")
    resets = ("made_field_goal", "rebound", "turnover", "foul")
    per = part("game_clock_scorebug", "shot_clock_resets")
    tg = _per_game(per, core_s, {k: sum(e["type"] in resets for e in det(k)["events"]) for k in core_s})
    got, reps, pg = [], [], {}
    for k in core_s:
        g, rep = draw([e for e in det(k)["events"] if e["type"] in resets], seed, f"resets|{k}", {"all": tg[k]})
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-STA-01", "shot_clock_resets", got, ("type",))
    _add(report, "GS-STA-01", "shot_clock_resets", per, got, _merge(reps), pg, unit="events",
         note="candidates are the play-by-play rows after which the shot clock resets or must not reset")
    bands = {"age_1_2_s": (1, 2), "age_3_5_s": (3, 5), "age_6_10_s": (6, 10)}
    hid = []
    for k in clock_games:
        for h in det(k)["cs"]["hidden"]:
            if h["pinned"] and 1 <= h["length"] <= 10:
                for age in range(1, h["length"] + 1):
                    band = next(b for b, (lo, hi) in bands.items() if lo <= age <= hi)
                    hid.append({"id": f"{k}|hid@{h['t0'] + age}", "game": k, "t": h["t0"] + age, "period": h["period"],
                                "band": band, "stretch": f"{k}|{h['t0']}", "pinned": h["pinned"]})
    per = part("game_clock_scorebug", "hidden_pinned_instants")
    want, got, rep, used_stretch = allocate(per, strata("game_clock_scorebug", "hidden_age")), [], {}, set()
    for band in sorted(want, key=lambda b: -bands[b][0]):   # the oldest band first: only long stretches can give it
        g, r = draw([h for h in hid if h["stretch"] not in used_stretch], seed, "hidden", {band: want[band]},
                    stratum=lambda h: h["band"], cluster=lambda h: h["stretch"])
        used_stretch |= {x["stretch"] for x in g}
        got += g
        rep.update(r)
    put("GS-STA-01", "hidden_pinned_instants", got, ("pinned",))
    pg = {}
    for g in got:
        pg[code[g["game"]]] = pg.get(code[g["game"]], 0) + 1
    _add(report, "GS-STA-01", "hidden_pinned_instants", per, got, rep, pg, unit="instants")
    med("hidden stretches of 1 to 10 s that the bug pins", [sum(1 for h in det(k)["cs"]["hidden"] if h["pinned"]
                                                               and 1 <= h["length"] <= 10) for k in clock_games])

    # ------------------------------------------------------------------ state: events
    core_e = with_state(core_k, "events")
    timing_e = with_state(timing, "events")
    ev_types = strata("timing_instants", "pbp_event_type")
    kind_of = lambda e: "free_throw" if e["type"] == "free_throw" else e["type"]  # noqa: E731
    per = part("timing_instants", "pbp_events")
    tg = _per_game(per, core_e)
    got, pg, natural, bug = [], {}, {}, {"bug_read_within_2_s": 0, "bug_hidden": 0}
    for k in core_e:
        timed = [e for e in det(k)["events"] if kind_of(e) in ev_types]
        g, _ = draw(timed, seed, f"pbp|{k}", {"all": tg[k]})
        got += g
        pg[code[k]] = len(g)
    for g in got:
        natural[kind_of(g)] = natural.get(kind_of(g), 0) + 1
        bug["bug_read_within_2_s" if g.get("bug_read") else "bug_hidden"] += 1
    put("GS-STA-02", "pbp_events", got, ("type",))
    _add(report, "GS-STA-02", "pbp_events", per, got,
         {t: {"target": round(per * s), "filled": natural.get(t, 0)} for t, s in ev_types.items()}, pg, unit="events",
         note=f"simple random sample; event-type shares are natural and reported. Bug at the event: {bug}")
    makes = {k: [e for e in det(k)["events"] if e["type"] == "made_field_goal"] for k in timing_e}
    all_makes = [e for k in timing_e for e in makes[k]]
    put("GS-STA-03", "field_goal_makes", all_makes, ("shot", "points"))
    _add(report, "GS-STA-03", "field_goal_makes", part("make_frames", "field_goal_makes"), census=[len(v) for v in makes.values()],
         status="census", unit="events", note="the same clips carry the score-change frame of GS-STA-02 (score_lag)")
    med("made field goals", [len(v) for v in makes.values()], 52)
    kinds = {}
    for e in all_makes:
        kinds[e["shot"]] = kinds.get(e["shot"], 0) + 1
    measured["make kinds on the timing games"] = {k: round(v / max(1, len(all_makes)), 3) for k, v in sorted(kinds.items())}
    trips = [dict(t, game=k) for k in timing_e for t in ft_trips(det(k)["events"]) if t["made"] > 0]
    per = part("make_frames", "free_throw_makes")
    got, rep = draw(trips, seed, "ft-makes", {"all": per})
    put("GS-STA-03", "free_throw_makes", got)
    _add(report, "GS-STA-03", "free_throw_makes", per, got, rep, unit="events")
    med("free-throw trips", [len(ft_trips(det(k)["events"])) for k in timing_e], 21)
    for name, types in (("game_clock_stop_lag", ("foul", "turnover")), ("shot_clock_reset_lag", ("rebound", "made_field_goal")),
                        ("team_foul_lag", ("foul",)), ("timeout_lag", ("timeout",)),
                        ("shot_clock_at_shot", ("made_field_goal", "missed_field_goal"))):
        per = part("timing_instants", name)
        tg = _per_game(per, timing_e)
        got, reps, pg = [], [], {}
        for k in timing_e:
            g, rep = draw([e for e in det(k)["events"] if e["type"] in types], seed, f"{name}|{k}", {"all": tg[k]})
            got += g
            reps.append(rep)
            pg[code[k]] = len(g)
        put("GS-STA-02", name, got, ("type",))
        _add(report, "GS-STA-02", name, per, got, _merge(reps), pg, unit="events")
    cuts = []
    for k in with_state(core_k, "cs"):
        S = det(k)["clock"]
        for a, b in zip(S, S[1:]):
            if a[1] == b[1] and (b[3] - a[3]) - (b[0] - a[0]) > 2:
                cuts.append({"id": f"cut@{a[0]}", "game": k, "t": a[0], "period": a[1], "candidate": "live_play_removed",
                             "seconds_missing": round((b[3] - a[3]) - (b[0] - a[0]), 1)})
        ev = [e for e in det(k)["events"] if e.get("wall") and e.get("t") is not None]
        for a, b in zip(ev, ev[1:]):
            gone = (b["wall"] - a["wall"]) - (b["t"] - a["t"])
            if a["period"] == b["period"] and b["wall"] >= a["wall"] and b["t"] >= a["t"] and gone > 20:
                cuts.append({"id": f"gap@{a['t']}", "game": k, "t": a["t"], "period": a["period"],
                             "candidate": "dead_time_removed", "seconds_missing": round(gone, 1)})
    measured["discontinuity candidates on the core games"] = {
        c: sum(x["candidate"] == c for x in cuts) for c in ("live_play_removed", "dead_time_removed")}
    per = part("timing_instants", "clock_discontinuities")
    got, rep = draw(cuts, seed, "cuts", {"all": per})
    put("GS-STA-02", "clock_discontinuities", got, ("seconds_missing", "candidate"))
    _add(report, "GS-STA-02", "clock_discontinuities", per, got, rep, unit="events",
         note="candidates: the game clock advances more than 2 s beyond the video time between two readings (live play "
              "removed), or the wall clock of two play-by-play rows advances more than 20 s beyond the video time "
              "(dead time removed). He keys the kind; a candidate may turn out to be no discontinuity")

    # dead-ball windows, calls, substitutions, restarts
    _calls = {}

    def calls_of(k):
        if k not in _calls:
            _calls[k] = [dict(c) for c in call_items(det(k).get("events") or [])]
        return _calls[k]

    stops = {k: [dict(s, game=k) for s in det(k)["cs"]["stop_spans"]] for k in with_state(timing, "cs")}
    hidden_rows = []
    for k in stops:
        spans = sorted((s["t0"] - 3, s["t1"]) for s in stops[k])
        lows = [a for a, _ in spans]
        last = -99
        for e in det(k).get("events") or []:
            dead = e["type"] in ("foul", "timeout", "jumpball", "technical") or \
                (e["type"] == "turnover" and e["id"] in {c["id"] for c in calls_of(k)})
            if not dead or e.get("t") is None or e["t"] - last < 6:
                continue
            j = bisect.bisect_right(lows, e["t"]) - 1
            if j >= 0 and spans[j][0] <= e["t"] <= spans[j][1] + 3:
                continue
            last = e["t"]
            stops[k].append({"id": f"row@{e['t']}", "game": k, "t0": max(0, e["t"] - 6), "t1": e["t"] + 6,
                             "period": e["period"], "from": "play_by_play_row_with_the_bug_hidden"})
            hidden_rows.append(k)
    med("dead-ball windows seen on the bug", [len(det(k)["cs"]["stop_spans"]) for k in stops], 100)
    med("dead-ball rows of the play-by-play with the bug hidden", [hidden_rows.count(k) for k in stops])
    put("GS-STA-05", "dead_ball_windows", [s for v in stops.values() for s in v])
    _add(report, "GS-STA-05", "dead_ball_windows", work("whistles_audio", "dead-ball windows"),
         census=[len(v) for v in stops.values()], status="census", unit="windows",
         note="stretches of the clock map in which the game clock stands; whistles, horns and the music flag are marked inside")
    calls = {k: calls_of(k) for k in core_e}
    nat_calls = {}
    for k in core_e:
        for c in calls[k]:
            nat_calls[c["call_kind"]] = nat_calls.get(c["call_kind"], 0) + 1
    measured["call candidates on the core games by proposed kind"] = dict(sorted(nat_calls.items()))
    ck = strata("whistles_audio", "call_kind")
    n86, n125 = part("whistles_audio", "call_latency"), part("officials_calls", "calls")
    tg125 = _per_game(n125, core_e)
    want = {k: allocate(tg125[k], ck) for k in core_e}
    got125, rep, per = draw_games(calls, seed, "calls", want, stratum=lambda c: c["call_kind"])
    _planned(rep, want)
    got86 = seeded_order(got125, seed, "calls-first")[:n86]
    put("GS-STA-05", "call_latency", got86, ("call_kind",))
    put("GS-STA-06", "calls", got125, ("call_kind",))
    _add(report, "GS-STA-05", "call_latency", n86, got86, None, None, unit="events",
         note="a seeded subsample of the calls of GS-STA-06, so every call of this set is a call item of that one")
    _add(report, "GS-STA-06", "calls", n125, got125, rep, {code[k]: n for k, n in per.items()}, unit="events",
         note="call kind is the play-by-play proposal (this feed has no foul type); he keys the real kind")
    fouls = [e for k in with_state(seven, "events") for e in det(k)["events"] if e["type"] == "foul"]
    scan = work("officials_calls", "looking through fouls for block or charge")
    got, rep = draw(fouls, seed, "foul-scan", {"all": scan})
    put("GS-STA-06", "block_charge_scan", got)
    _add(report, "GS-STA-06", "block_charge_scan", scan, got, rep, unit="events",
         note="fouls of the seven games of the set, in seeded order; block or charge is found by eye")
    med("fouls", [sum(e["type"] == "foul" for e in det(k)["events"]) for k in core_e])
    subs = {k: [dict(w, game=k) for w in sub_windows(det(k)["events"])] for k in with_state(seven, "events")}
    allsubs = [w for v in subs.values() for w in v]
    for w in allsubs:
        cs = det(w["game"]).get("cs")
        if cs:
            w["t"], w["bug_read"] = locate(cs, w["G"])
    put("GS-STA-08", "sub_windows", allsubs, ("dead_ball", "players_changed"))
    nat = {}
    for w in allsubs:
        for dim in ("dead_ball", "players_changed"):
            nat.setdefault(dim, {}).setdefault(w[dim], 0)
            nat[dim][w[dim]] += 1
    _add(report, "GS-STA-08", "sub_windows", part("substitutions", "sub_windows"), census=[len(v) for v in subs.values()],
         status="census", unit="windows",
         note="natural shares: " + json.dumps({d: {k: round(v / len(allsubs), 3) for k, v in sorted(c.items())}
                                               for d, c in nat.items()}) if allsubs else None)
    med("substitution windows", [len(v) for v in subs.values()], 35)
    trips7 = [dict(t, game=k) for k in with_state(seven, "events") for t in ft_trips(det(k)["events"])]
    per = part("restarts", "ft_formations")
    got, rep = draw(trips7, seed, "ft-trips", {"all": per})
    put("GS-STA-07", "ft_formations", got, ("attempts",))
    _add(report, "GS-STA-07", "ft_formations", per, got, rep, unit="events")
    med("timeouts", [sum(e["type"] == "timeout" for e in det(k)["events"]) for k in with_state(seven, "events")], 14)

    # ------------------------------------------------------------------ possessions: one seeded order per game
    P = {k: [p for p in det(k)["possessions"] if p["aligned"]] for k in with_state(six, "possessions")}
    med("possessions in the play-by-play cut", [len(det(k)["possessions"]) for k in P], 135)
    med("possessions without a video alignment", [len(det(k)["possessions"]) - len(P[k]) for k in P])
    five_p = [k for k in five if k in P]
    core_p = [k for k in core_k if k in P]
    start3 = {"live": 0.7, "trans": 0.1, "dead_ball_restart": 0.2}
    team2 = {"msu": 0.5, "opponent": 0.5}
    chosen = {}

    phase1 = {}   # (set, part) -> {(game, stratum name): inclusion probability} of an earlier draw, for first_p

    def poss_draw(set_id, name, keys, total, stratum, targets_of, pool_of=lambda k: P[k], first=None, unit="possessions",
                  note=None, keys_out=("offense", "start", "start_after", "tempo", "kind", "clutch", "after_timeout"),
                  first_p=None):
        tg = _per_game(total, keys)
        want = {k: targets_of(tg[k]) for k in keys}
        got, rep, per = draw_games({k: pool_of(k) for k in keys}, seed, "possessions", want, stratum=stratum, first=first,
                                   first_p=first_p)
        phase1[(set_id, name)] = ({(g["game"], g["stratum"]): g["inclusion_probability"] for g in got}, stratum)
        _planned(rep, want)
        put(set_id, name, got, keys_out)
        chosen[(set_id, name)] = {g["id"] for g in got}
        _add(report, set_id, name, total, got, rep, {code[k]: n for k, n in per.items()}, unit=unit, note=note)
        return got

    by_team_start = lambda p: (p["offense"], p["start"])  # noqa: E731
    n_full = work("control_state", "full possessions")
    kind2 = strata("control_state", "possession_kind")
    poss_draw("GS-STA-04", "full_possessions", core_p, n_full, lambda p: (p["kind"], p["offense"]),
              lambda n: cross_strata(n, kind2, team2), note="scramble = offensive rebound, block, steal or jump ball in the rows")
    full = chosen[("GS-STA-04", "full_possessions")]

    def p_of(draw_key, only=lambda p: True):
        """Probability with which a possession was in an earlier draw (0 where that draw held nothing of its stratum)."""
        table, strat = phase1[draw_key]
        return lambda p: table.get((p["game"], _name(strat(p))), 0.0) if only(p) else 0.0
    p_full = p_of(("GS-STA-04", "full_possessions"))
    back = lambda p: p["start_after"] in ("make", "miss", "live_turnover", "period_start")  # noqa: E731
    cross = poss_draw("GS-STA-04", "crossings", core_p, part("control_state", "crossings"), lambda p: "all",
                      lambda n: {"all": n}, pool_of=lambda k: [p for p in P[k] if back(p)],
                      note="frame: possessions that start after a make, a defensive rebound, a steal or a period start "
                           "(proxy for control in the backcourt). A simple random sample per game: no possession is "
                           "forced in, so every crossing has one weight")
    measured["crossings that lie in fully labelled possessions"] = {
        "crossings": len(cross), "in_fully_labelled_possessions": sum(1 for c in cross if c["id"] in full)}
    n_inb = part("control_state", "inbounds")
    place = strata("control_state", "inbound_place")
    after_score = place.pop("backcourt_end_line_after_score")
    tg = _per_game(n_inb, core_e)
    rows = {k: [dict(e, place="after_score") for e in det(k)["events"] if e["type"] == "made_field_goal"] +
               [dict(e, place="sideline_or_baseline") for e in det(k)["events"] if e["type"] in ("timeout", "jumpball")] +
               [dict(c, place="sideline_or_baseline") for c in calls_of(k) if c["call_kind"] != "shooting_foul"]
            for k in core_e}
    want = {k: allocate(tg[k], {"after_score": after_score, "sideline_or_baseline": sum(place.values())}) for k in core_e}
    got, rep, per = draw_games(rows, seed, "inbounds", want, stratum=lambda e: e["place"],
                               gap=(lambda e: e["game"], lambda e: e["G"], 1))
    _planned(rep, want)
    put("GS-STA-04", "inbounds", got, ("place", "type"))
    _add(report, "GS-STA-04", "inbounds", n_inb, got, rep, {code[k]: n for k, n in per.items()}, unit="events",
         note="frame: the play-by-play rows after which the ball is thrown in (made field goals; fouls without shots, "
              "violations, timeouts and held balls). Sideline against frontcourt baseline is not in the feed: he keys it. "
              "Inbounds inside the fully labelled possessions are taken first when the item is opened")
    n_scr = work("screens", "tagging pass") + sets["screens"]["existing_tags_kept"]["value"]
    per_poss = sets["screens"]["n"]["per_stratum"].get("possessions", "")
    spp = core["budget"]["params"]["screens_per_possession"]["value"]
    per_game_scr = round(n_scr / spp / max(1, len(five)))
    n_scr_poss = per_game_scr * len(five_p)
    poss_draw("GS-TAC-02", "possessions_to_tag", five_p, n_scr_poss, by_team_start, lambda n: cross_strata(n, team2, start3),
              note=f"{per_game_scr} possessions per game (the record: {per_poss}); he tags until 60 ball screens and 40 off-ball "
                   f"screens per game, {n_scr} tags in all. blob and slob are one stratum here: he keys which")
    tagged = chosen[("GS-TAC-02", "possessions_to_tag")]
    census = [len(det(k)["possessions"]) for k in five_p]
    put("GS-TAC-08", "possession_census", [p for k in five_p for p in det(k)["possessions"]], ("offense", "start"))
    _add(report, "GS-TAC-08", "possession_census", part("defense_schemes", "possession_census"), census=census,
         status="census", unit="possessions")
    n_chain = work("ball_actions", "chain-pass chances watched")
    n_scan = n_chain + work("ball_actions", "drive-scan chances watched")
    n_starts = part("chance_starts", "chance_starts")
    in_full = lambda p: p["id"] in full  # noqa: E731
    for set_id, name, total in (("GS-TAC-04", "chain_pass_chances", n_chain), ("GS-TAC-11", "chance_starts", n_starts),
                                ("GS-TAC-04", "drive_scan_chances", n_scan)):
        poss_draw(set_id, name, five_p, total, by_team_start, lambda n: cross_strata(n, team2, start3), first=in_full,
                  first_p=p_full)
    nested = chosen[("GS-TAC-04", "chain_pass_chances")] <= chosen[("GS-TAC-11", "chance_starts")] \
        <= chosen[("GS-TAC-04", "drive_scan_chances")]
    measured["shared order"] = {
        "chain-pass chances inside the chance-start chances inside the drive scan": bool(nested),
        "fully labelled control-state possessions that are also chance-start chances":
            len(full & chosen[("GS-TAC-11", "chance_starts")])}
    n_focal = work("cuts_primitives", "focal players")
    p_tagged = p_of(("GS-TAC-02", "possessions_to_tag"))
    poss_draw("GS-TAC-03", "focal_possessions", five_p, n_focal, by_team_start, lambda n: cross_strata(n, team2, start3),
              first=lambda p: p["id"] in tagged and p["offense"] == "msu",
              first_p=p_of(("GS-TAC-02", "possessions_to_tag"), only=lambda p: p["offense"] == "msu"))
    set_start = lambda p: "after_timeout" if p["after_timeout"] else "dead_ball_restart" \
        if p["start"] == "dead_ball_restart" else "live"  # noqa: E731
    poss_draw("GS-TAC-10", "set_chances", five_p, part("sets_compositions", "set_chances"), set_start,
              lambda n: allocate(n, {"live": 0.7, "after_timeout": 0.1, "dead_ball_restart": 0.2}),
              pool_of=lambda k: [p for p in P[k] if p["offense"] == "msu" and p["tempo"] == "half_court_proxy"],
              first=lambda p: p["id"] in tagged, first_p=p_tagged)
    n_def = next(p["clusters"] for p in sets["defense_matchups"]["n"]["parts"] if p["name"] == "defender_instants")
    poss_draw("GS-TAC-07", "defender_instant_possessions", five_p, n_def, lambda p: p["offense"],
              lambda n: allocate(n, team2), pool_of=lambda k: [p for p in P[k] if p["tempo"] == "half_court_proxy"],
              note="two instants at least 5 s apart are drawn inside each possession when it is opened; the defense "
                   "is the other team")
    brk = strata("transition", "break_stratum")
    half = part("transition", "changes") // 2
    gain = lambda p: "defensive_rebound" if p["start_after"] == "miss" else "steal_or_live_turnover" \
        if p["start_after"] == "live_turnover" else "made_basket_quick_inbound"  # noqa: E731
    is_break = lambda p: p["tempo"] == "transition_proxy" or (p["start_after"] == "make"
                                                              and p["first_G"] - p["start_G"] <= TRANSITION_PROXY_S)  # noqa: E731
    st = strata("transition", "start_type")
    poss_draw("GS-TAC-09", "changes_break_like", five_p, half, lambda p: (gain(p), p["offense"]),
              lambda n: cross_strata(n, st, team2),
              pool_of=lambda k: [p for p in P[k] if is_break(p) and p["start_after"] in ("miss", "live_turnover", "make")],
              note=f"strata shares of the record: {brk}; break-like = first action within 8 s of game clock")
    st2 = {k: v for k, v in st.items() if k != "made_basket_quick_inbound"}
    poss_draw("GS-TAC-09", "changes_other", five_p, half, lambda p: (gain(p), p["offense"]),
              lambda n: cross_strata(n, st2, team2),
              pool_of=lambda k: [p for p in P[k] if not is_break(p) and p["start_after"] in ("miss", "live_turnover")])
    touches = poss_draw("GS-VIS-08", "touch_possessions", core_p, part("ball_event_times", "touches"), lambda p: "all",
                        lambda n: {"all": n}, unit="possessions",
                        note="one touch per possession: the first touch for 15 % of the items, else the k-th touch "
                             "(k = 2 to 4; a shorter possession gives its last touch)")
    for t in manifests["GS-VIS-08"]["touch_possessions"]:
        first_touch = u(seed, "touch-kind", t["id"]) < 0.15
        t["touch_start"] = "rebound_steal_or_throw_in" if first_touch else "pass"
        t["touch_rank"] = 1 if first_touch else 2 + int(u(seed, "touch-rank", t["id"]) * 3)
    del touches
    aft = [p for k in with_state(six, "possessions") for p in det(k)["possessions"] if p["after_timeout"]]
    put("GS-STA-07", "after_timeout_possessions", aft, ("offense",))
    _add(report, "GS-STA-07", "after_timeout_possessions", part("restarts", "after_timeout_possessions"), aft,
         status="census", unit="possessions",
         note="on the games with a possession cut; the source-tier replay adds its own once its cut exists")
    dbr = {k: [p for p in P[k] if p["start"] == "dead_ball_restart"] for k in P}
    n_fc = part("restarts", "frontcourt_throw_ins")
    tg = _per_game(n_fc, list(dbr), {k: len(v) for k, v in dbr.items()})
    got, reps, pg = [], [], {}
    for k in dbr:
        g, rep = draw(dbr[k], seed, f"possessions|{k}", {"all": tg[k]})
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-STA-07", "frontcourt_throw_ins", got, ("offense",))
    _add(report, "GS-STA-07", "frontcourt_throw_ins", n_fc, got, _merge(reps), pg, unit="possessions",
         note="frame: possessions that start from a dead ball other than a made basket; backcourt ones are rejected by his key")

    # shots and turnovers from the play-by-play
    shot_k = lambda e: "jump_shot" if e["shot"] == "jump_shot" else "layup_or_dunk"  # noqa: E731
    res_k = lambda e: "made" if e["type"] == "made_field_goal" else "missed"  # noqa: E731
    is_shot = lambda e: e["type"] in ("made_field_goal", "missed_field_goal")  # noqa: E731
    five_e = with_state(five, "events")
    n_shots = work("ball_actions", "shot items")
    tg = _per_game(n_shots, five_e)
    want = {k: cross_strata(tg[k], strata("ball_actions", "shot_kind"), strata("ball_actions", "shot_result")) for k in five_e}
    got, rep, per = draw_games({k: [e for e in det(k)["events"] if is_shot(e)] for k in five_e}, seed, "shots", want,
                               stratum=lambda e: (shot_k(e), res_k(e)))
    _planned(rep, want)
    put("GS-TAC-04", "shot_items", got, ("shot", "type", "team"))
    _add(report, "GS-TAC-04", "shot_items", n_shots, got, rep, {code[k]: n for k, n in per.items()}, unit="events",
         note="the same items carry the contest keys (GS-TAC-05), the rim defender and landing flag (GS-TAC-07) "
              "and the spot key (GS-TAC-12)")
    n_spots = part("named_spot_calibration", "shot_spots")
    rng = strata("named_spot_calibration", "shot_range")
    located = {k: [e for e in det(k)["events"] if is_shot(e) and e.get("located")] for k in five_e}
    tg = _per_game(n_spots, five_e)
    want = {k: allocate(tg[k], rng) for k in five_e}
    got, rep, per = draw_games(located, seed, "shot-spots", want,
                               stratum=lambda e: "three_pointer" if e.get("range") == "three_pointer" else "other")
    _planned(rep, want)
    put("GS-TAC-12", "shot_spots", got, ("type", "team"))
    _add(report, "GS-TAC-12", "shot_spots", n_spots, got, rep, {code[k]: n for k, n in per.items()}, unit="events",
         note="play-by-play shot rows that carry a coordinate, opened directly (not through the shot items of GS-TAC-04). "
              "Three-point tries are over-drawn so that twelve corner threes are among them; the coordinate itself is "
              "never shown and is not read by the draw")
    shots_all = [e for k in five_e for e in det(k)["events"] if is_shot(e)]
    measured["play-by-play shot rows with a coordinate on the five tactics games"] = {
        "shots": len(shots_all), "with_coordinate": sum(1 for e in shots_all if e.get("located")),
        "three_point_tries_with_coordinate": sum(1 for e in shots_all if e.get("located") and e.get("range") == "three_pointer")}
    n_vs = part("ball_event_times", "shots")
    tg = _per_game(n_vs, core_e)
    sr = strata("ball_event_times", "shot_result")
    got, reps, pg = [], [], {}
    for k in core_e:
        g, rep = draw([e for e in det(k)["events"] if is_shot(e)], seed, f"shots|{k}",
                      allocate(tg[k], {"made": sr["make"], "missed": sr["miss"]}), stratum=res_k)
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-VIS-08", "shots", got, ("shot", "type"))
    _add(report, "GS-VIS-08", "shots", n_vs, got, _merge(reps), pg, unit="events")
    n_key = part("ball_event_times", "jump_shot_key_moments")
    jumpers = seeded_order([e for e in got if e["shot"] == "jump_shot"], seed, "key-moments")
    put("GS-VIS-08", "jump_shot_key_moments", jumpers[:n_key], ("shot", "type"))
    _add(report, "GS-VIS-08", "jump_shot_key_moments", n_key, jumpers[:n_key], None, None, status="derived", unit="events",
         note=f"the first {n_key} jump shots, in seeded order, among the {len(got)} shot items of this set "
              f"({len(jumpers)} of them are jump shots); the first "
              f"{part('ball_event_times', 'release_body_points') // 12} of these also get the body points at the release")
    id_e = with_state(six, "events")
    per_shooter = {}
    for k in id_e:
        for e in det(k)["events"]:
            if is_shot(e) and e["shot"] == "jump_shot" and e["team"] == "msu" and e.get("shooter") is not None:
                per_shooter[e["shooter"]] = per_shooter.get(e["shooter"], 0) + 1
    measured["MSU jump shots on the six identity games, per shooter"] = {
        "games": len(id_e), "shooters": len(per_shooter), "jump_shots": sum(per_shooter.values()),
        "shooters_with_at_least_10": sum(v >= 10 for v in per_shooter.values()),
        "shooters_with_at_least_20": sum(v >= 20 for v in per_shooter.values()),
        "shooters_with_at_least_30": sum(v >= 30 for v in per_shooter.values())}
    n_reb = part("footwork_contact_hustle", "rebound_items")
    tg = _per_game(n_reb, five_e)
    mk = strata("footwork_contact_hustle", "miss_kind")
    got, reps, pg = [], [], {}
    for k in five_e:
        g, rep = draw([e for e in det(k)["events"] if e["type"] == "missed_field_goal"], seed, f"misses|{k}",
                      allocate(tg[k], mk), stratum=shot_k)
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-TAC-05", "rebound_items", got, ("shot",))
    _add(report, "GS-TAC-05", "rebound_items", n_reb, got, _merge(reps), pg, unit="events")
    tos = {k: [e for e in det(k)["events"] if e["type"] == "turnover"] for k in core_e}
    put("GS-TAC-01", "core_census", [e for v in tos.values() for e in v], ("team",))
    _add(report, "GS-TAC-01", "core_census", part("turnovers", "core_census"), census=[len(v) for v in tos.values()],
         status="census", unit="items", note="play-by-play turnover rows; caption hits and the session's missing-event "
                                              "candidates are added when the census opens")
    med("turnover rows", [len(v) for v in tos.values()], 22)

    def live_rows(k):
        st = {(e["period"], e["sec"]) for e in det(k)["events"] if e["type"] == "steal"}
        return sum(1 for e in det(k)["events"] if e["type"] == "turnover" and (e["period"], e["sec"]) in st)
    census_games = with_state(core_k + extra_k + light_k, "events")
    measured["turnover rows with a steal row at the same clock (proxy for live-ball turnovers)"] = {
        "core_games": sum(live_rows(k) for k in core_e), "core_and_extra_games": sum(live_rows(k) for k in with_state(six, "events")),
        "core_extra_and_light_games": sum(live_rows(k) for k in census_games), "games_in_the_widest_count": len(census_games),
        "turnover_rows_in_the_widest_count": sum(sum(e["type"] == "turnover" for e in det(k)["events"]) for k in census_games)}

    # ------------------------------------------------------------------ vision: stills and windows
    gf_total = core["budget"]["passes"]["shared"]["PASS-01"]["list_size"]["value"]
    core_c = with_state(core_k, "cs")
    tgt = _per_game(gf_total, core_c)
    blocks = {b: (hi - lo) / 2400 for b, (lo, hi) in TIME_BLOCKS.items()}
    got, reserve, reps, pg, live_frame = [], [], [], {}, []
    for k in core_c:
        cs = det(k)["cs"]
        running = [dict(s, game=k, block=time_block(s["G"])) for s in cs["seconds"] + cs["ran_hidden"] if s["running"]]
        live_frame.append(len(running) / max(1.0, sum(1 for p in {s["period"] for s in cs["seconds"]}) * 1200.0))
        setup = [dict(s, id=f"setup@{s['t']}", game=k, block="restart_set_up", t=max(0, s["t"] - 3))
                 for s in cs["starts"]]
        n_setup = round(tgt[k] * 0.05)
        tg = allocate(tgt[k] - n_setup, blocks)
        both, rep = draw(running, seed, f"gold-frames|{k}", {b: n + n // 2 for b, n in tg.items()},
                         stratum=lambda s: s["block"], gap=(lambda s: s["game"], lambda s: s["t"], 5))
        g2, rep2 = draw(setup, seed, f"gold-setups|{k}", {"restart_set_up": n_setup}, stratum=lambda s: s["block"])
        seen, g, r = {b: 0 for b in tg}, [], []
        for x in both:   # the first n of each block, in the order of the draw, are the list; the rest are the reserve
            seen[x["block"]] += 1
            (g if seen[x["block"]] <= tg[x["block"]] else r).append(x)
        for b in tg:
            rep[b].update(target=tg[b], filled=min(tg[b], rep[b]["filled"]))
        got += g + g2
        reserve += r
        reps += [rep, rep2]
        pg[code[k]] = len(g) + len(g2)
    # one list in seeded order across the games: floor points take the first 294, ball frames the first 392
    got = seeded_order(got, seed, "gold-frame-list", key=lambda s: f"{s['game']}|{s['id']}")
    for i, s in enumerate(got):
        s["list_rank"] = i + 1
        s["id"] = f"{s['game']}|{s['id']}"
    put("gold_frames", "list", got, ("list_rank", "block"))
    put("gold_frames", "reserve", [dict(s, id=f"{s['game']}|{s['id']}") for s in reserve], ("block",))
    _add(report, "gold_frames", "list", gf_total, got, _merge(reps), pg, unit="stills",
         note="one list for GS-VIS-01, 02, 03, 07, 09 and the role stills of GS-STA-06; uniform over the seconds in which "
              "the clock runs (blocks in proportion to their game time), stills at least 5 s apart, 5 % restart set-ups; "
              f"a reserve of {len(reserve)} stills replaces rejected draws (replay or close-up) in seeded order")
    med("share of the running game clock inside the frame of the still draws", [round(x, 3) for x in live_frame],
        unit="share per core game; the rest is hidden stretches the bug does not pin")
    n_fp, n_ball = sets["floor_points"]["n"]["clusters"], sets["ball_frames"]["n"]["clusters"]
    n_box = next(q["clusters"] for q in sets["person_boxes"]["n"]["parts"] if q["name"] == "designated_team_boxes")
    for set_id, n_first in (("GS-VIS-09", n_fp), ("GS-VIS-07", n_ball), ("GS-VIS-01", n_box)):
        firsts = got[:n_first]
        pgf = {}
        for s in firsts:
            pgf[code[s["game"]]] = pgf.get(code[s["game"]], 0) + 1
        _add(report, set_id, "gold_frames_prefix", n_first, firsts, None, pgf, status="derived", unit="stills",
             note=f"the first {n_first} stills of the gold-frame list")
    six_d = [k for k in six if det(k).get("duration_s")]
    inst, pg = [], {}
    for k in six_d:
        dur, start = det(k)["duration_s"], u(seed, "shot-type-start", k) * 12.0
        n = int((dur - start) // 12) + 1
        for i in range(n):
            inst.append({"id": f"{k}|inst{i:04d}", "game": k, "t": round(start + 12.0 * i, 2)})
        pg[code[k]] = n
    put("GS-VIS-11", "instants", inst)
    n_inst = part("shot_type_segments", "main_camera_frames") + part("shot_type_segments", "other_frames")
    _add(report, "GS-VIS-11", "instants", n_inst, inst, None, pg, unit="instants",
         note="systematic: one instant every 12 s of the recording from a seeded start; the main-camera share is his key")
    med("recording length in minutes", [det(k)["duration_s"] / 60 for k in six_d], 76.5)
    # jersey anchors
    rec = strata("jersey_numbers", "recording")
    n_read = part("jersey_numbers", "read_rate_windows")
    n_core = allocate(n_read, rec)["core_720p30"]
    tg = _per_game(n_core, core_c)
    got, reps, pg = [], [], {}
    for k in core_c:
        secs = [dict(s, game=k, block=time_block(s["G"])) for s in det(k)["cs"]["seconds"]]
        g, rep = draw(secs, seed, f"jersey|{k}", allocate(tg[k], blocks), stratum=lambda s: s["block"],
                      gap=(lambda s: s["game"], lambda s: s["t"], 10))
        for a in g:
            a["team"] = "home" if u(seed, "jersey-team", k, a["id"]) < 0.5 else "away"
            a["player_rank_from_left"] = 1 + int(u(seed, "jersey-rank", k, a["id"]) * 5)
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-VIS-05", "read_rate_windows_core", got, ("block", "team", "player_rank_from_left"))
    _add(report, "GS-VIS-05", "read_rate_windows_core", n_core, got, _merge(reps), pg, unit="windows",
         part_of="read_rate_windows")
    tier_d = [k for k in tier_k if det(k).get("duration_s")]
    n_tier = n_read - n_core
    got = []
    for k in tier_d:
        dur = det(k)["duration_s"]
        cand = [{"id": f"anchor@{t}", "game": k, "t": t} for t in range(0, int(dur), 10)]
        g, _ = draw(cand, seed, f"jersey|{k}", {"all": n_tier * 2})
        for a in g:
            a["team"] = "home" if u(seed, "jersey-team", k, a["id"]) < 0.5 else "away"
            a["player_rank_from_left"] = 1 + int(u(seed, "jersey-rank", k, a["id"]) * 5)
        got += g
    put("GS-VIS-05", "read_rate_windows_source_tier", got, ("team", "player_rank_from_left"))
    _add(report, "GS-VIS-05", "read_rate_windows_source_tier", n_tier, got[:n_tier] if got else [], None, None,
         status="drawn_over_the_recording" if got else "waits_for_the_recording", unit="windows",
         part_of="read_rate_windows",
         note="the replay has no clock map yet: anchors are drawn over the whole recording, twice the count, and a still "
              "outside a period is rejected with one key")
    # identity: dense blocks of 5 live minutes; the record gives the live minutes per game (its exposure plan)
    dense = next(q for q in sets["identity_player_frames"]["n"]["parts"] if q["name"] == "dense_truth")
    n_blocks = int(round(dense["basis"]["args"]["round_exposure_to"] * 60 / DENSE_BLOCK_LIVE_S))
    if n_blocks > len(DENSE_BLOCKS):
        raise ValueError(f"the identity record asks {n_blocks} dense blocks per game; the sampler places {len(DENSE_BLOCKS)}")
    block_names = list(DENSE_BLOCKS)[:n_blocks] if n_blocks < len(DENSE_BLOCKS) else list(DENSE_BLOCKS)
    crossings_per_game = next(x["per_game"] for x in sets["identity_player_frames"]["n"]["derived"] if x["name"] == "crossings")
    id_games = [k for k in six if det(k).get("possessions") and det(k).get("events")]
    blocks_out, subs_in = [], []
    for k in id_games:
        poss = sorted(det(k)["possessions"], key=lambda p: p["n"])
        sw = [w["G"] for w in sub_windows(det(k)["events"])]
        best = None
        for attempt in range(200):
            combo, count = [], 0
            for b in block_names:
                lo, hi = DENSE_BLOCKS[b]
                cands = [p for p in poss if p["aligned"] and (lo <= p["start_G"] <= max(lo, hi - DENSE_BLOCK_LIVE_S)
                                                              or p["start_G"] < lo < p["end_G"])]
                if not cands:
                    continue
                p0 = seeded_order(cands, seed, f"id-block|{k}|{b}|{attempt}")[0]
                end = next((p for p in poss if p["n"] >= p0["n"] and p["end_G"] - p0["start_G"] >= DENSE_BLOCK_LIVE_S), poss[-1])
                combo.append({"id": f"{k}|{b}", "game": k, "block": b, "G0": p0["start_G"], "G1": end["end_G"],
                              "start_v": p0["start_v"], "end_v": end["end_v"], "possessions": end["n"] - p0["n"] + 1})
                count += sum(1 for g in sw if p0["start_G"] - 1 <= g <= end["end_G"] + 1)
            if best is None or count > best[1]:
                best = (combo, count, attempt)
            if count >= 5:
                break
        blocks_out += best[0]
        subs_in.append(best[1])
    put("GS-VIS-04", "dense_blocks", blocks_out, ("block", "G0", "G1", "possessions"))
    _add(report, "GS-VIS-04", "dense_blocks", n_blocks * len(six), blocks_out, None,
         {code[k]: sum(1 for b in blocks_out if b["game"] == k) for k in id_games}, unit="blocks of 5 live minutes",
         note=f"substitution windows inside the {n_blocks} blocks per game: min {min(subs_in) if subs_in else 0} (5 are asked). "
              f"Crossings ({crossings_per_game} per game) are counted once detections exist; a game below "
              f"{crossings_per_game} takes the next block combination of the same seeded order. Only the main-camera "
              "minutes of a block count as exposure, and they are measured when the tracks are verified")
    for name, why in (("crossings_per_block", "the tracker's crossing detector counts box overlaps of two players per "
                       "block; the count decides whether the seeded combination stands"),
                      ("orientation_slices", "the slice of a player-frame is his key on the gold frames (GS-VIS-02); "
                       "the balanced draw of 266 per slice is made on pose estimates of the dense blocks"),
                      ("encounter_and_chain_boundary_windows", "the frames within 1 s of cuts, chain boundaries and "
                       "encounters come from the tracker's own chains; truth stays on the hand-verified tracks")):
        _add(report, "GS-VIS-04", name, None, status=AFTER_P1, note=why, games=six)
    _add(report, "GS-VIS-02", "event_window_top_up", part("pose_orientation", "slice_sample"), status=AFTER_P1,
         games=core_k,
         note="rare slices (airborne, on the floor, bent over) are topped up from 1 to 2 s windows around play-by-play "
              "shots, rebounds, blocks, fouls and turnovers; which still holds which slice is his key, or a pose "
              "estimate of a model that is not the system under test. The windows themselves are the events of the "
              "core games in this manifest")
    clip_kinds = strata("full_tracks", "clip_kind")
    core_blocks = [b for b in blocks_out if b["game"] in core_k]
    cands = []
    for b in core_blocks:
        d = det(b["game"])
        for p in d["possessions"]:
            if b["G0"] <= p["start_G"] and p["end_G"] <= b["G1"] and p["aligned"]:
                paint = any(e["type"] == "missed_field_goal" and e["shot"] != "jump_shot"
                            and p["start_G"] <= e["G"] <= p["end_G"] for e in d["events"])
                kind = "transition" if p["tempo"] == "transition_proxy" else "crowded_paint" if paint else "half_court_set"
                cands.append(dict(p, clip_kind=kind, t=p["start_v"]))
    n_clips = part("full_tracks", "track_clips")
    got, rep = draw(cands, seed, "track-clips", allocate(n_clips, clip_kinds), stratum=lambda p: p["clip_kind"],
                    gap=(lambda p: p["game"], lambda p: p["t"], 30))
    put("GS-VIS-10", "track_clips", got, ("clip_kind",))
    pg = {}
    for g in got:
        pg[code[g["game"]]] = pg.get(code[g["game"]], 0) + 1
    _add(report, "GS-VIS-10", "track_clips", n_clips, got, rep, pg, unit="clips",
         note="clip starts inside the seeded dense blocks on the core games, at least 30 s apart. The clips carry their "
              "own hand-verified tracks; the dense identity set, if it is labelled, reuses them")
    n_runs = part("full_tracks", "line_crossings")
    tg = _per_game(n_runs, core_p, {k: sum(1 for p in P[k] if is_break(p)) for k in core_p})
    got, reps, pg = [], [], {}
    for k in core_p:
        g, rep = draw([p for p in P[k] if is_break(p)], seed, f"runs|{k}", {"all": tg[k]})
        got += g
        reps.append(rep)
        pg[code[k]] = len(g)
    put("GS-VIS-10", "line_crossings", got, ("offense", "start_after"))
    _add(report, "GS-VIS-10", "line_crossings", n_runs, got, _merge(reps), pg, unit="runs",
         note="break-like possessions of the core games (first action within 8 s of game clock): one run of one player "
              "between two painted lines per possession, picked by him; a possession with no such run in frame is "
              "rejected with one key and the next of the seeded order takes its place")

    # sets with no draw of their own, and what waits
    # (why, the largest part of the record these items are, the games of the items they ride on)
    derived = {
        "GS-VIS-03": ("team labels ride on the boxes of GS-VIS-01; referee boxes on gold frames 1-158; kit labels: all recordings",
                      part("team_labels", "player_team_labels"), core_k),
        "GS-VIS-06": ("dropped by the owner on 3 Dec 2026 (OQ-V4); the record is kept until the requirement row is removed",
                      part("appearance_cards", "card_items"), core_k),
        "GS-TAC-06": ("no draw: every possession with the post flag of the census (GS-TAC-08)",
                      part("bigs_post", "post_items"), five),
        "GS-TAC-12": ("drive responses ride on the 86 drives of GS-TAC-04; the shot spots are drawn above",
                      part("named_spot_calibration", "drive_responses"), five),
        "GS-TAC-13": ("items are touches of GS-VIS-08 and pass reactions of GS-TAC-07",
                      part("decision_reaction_timing", "rated_decisions"), core_k),
        "GS-TAC-14": ("coach clips come from the instants GS-VIS-11 keys as bench or coach view; conduct clips from the "
                      "dead-ball windows of GS-STA-05", part("bench_and_coach", "coach_clips"), six),
    }
    for sid, (why, planned, on) in derived.items():
        _add(report, sid, "items", planned, status="derived", note=why, games=on)
    dev_k = role.get("development", [])
    interim_k = role.get("interim", [])
    gold_only = [k for k in sel["coded"] if k not in set(role["hold"])]   # the hold game is labelled after the freeze
    by_key = {g["key"]: g for g in pool}
    with_map = [k for k in gold_only if by_key[k].get("clock_availability") is not None]
    with_rows = [k for k in gold_only if (by_key[k].get("possessions_cut") or 0) > 0 or det(k).get("events")]
    for sid, name, target, games_in, per, unit in (
            ("GS-STA-04", "basket_attacked", part("control_state", "basket_attacked"), with_map, 2, "halves"),
            ("GS-STA-07", "opening_tips", part("restarts", "opening_tips"), with_rows, 1, "tips"),
            ("GS-VIS-03", "kit_labels", part("team_labels", "kit_labels"), gold_only, 1, "recordings")):
        have = per * len(games_in)
        _add(report, sid, name, target, census=[per] * min(len(games_in), -(-target // per)) if games_in else [0],
             status="census", unit=unit, games=games_in[:min(len(games_in), -(-target // per))],
             note=f"one item per {'half' if per == 2 else 'recording'} of the coded gold games that can give it: "
                  f"{have} exist; no development game gives one")
    used = {it["game"] for parts in manifests.values() for items in parts.values() for it in items if it.get("game")}
    leaks = sorted(code.get(k, k) for k in used & set(dev_k))
    if leaks:
        raise ValueError(f"gold items drawn on development games: {leaks}")
    strays = sorted(code.get(k, k) for k in used - set(sel["coded"]))
    if strays:
        raise ValueError(f"gold-v1 items drawn on games without a gold-v1 role: {strays}")
    v0_in_dev = sorted(code.get(k, k) for k in set(sel["gold_v0"]) & set(dev_k))
    if v0_in_dev or not set(sel["gold_v0"]) <= set(sel["held_out"]):
        raise ValueError(f"gold v0 games in the development pool or outside the register: {v0_in_dev}")
    for k in sel["added"]:   # an added recording is in no draw: nothing of gold-v1 may lie on it
        if k in used:
            raise ValueError(f"gold-v1 items drawn on a recording added after the draw: {code[k]}")
    measured["split by game"] = {
        "recordings": len(pool), "held_out_recordings": len(sel["held_out"]),
        "held_out_with_a_gold_item": len(sel["coded"]) + len(interim_k),
        "held_out_added_after_the_draw": len(role.get("frame_rate_tier", [])),
        "development_training_added_after_the_draw": sum(k in set(dev_k) for k in sel["added"]),
        "coded_gold_v1_games": len(sel["coded"]), "interim_gold_v0_games": len(interim_k),
        "gold_v0_games": len(sel["gold_v0"]), "development": len(dev_k),
        "development_games_that_hold_a_manifest_item": len(leaks),
        "development_games_that_hold_a_gold_v0_item": len(v0_in_dev),
        "single_item_recordings": len(sel["single_item"])}
    waits = []
    for k in tier_k + hold_k:
        d = det(k)
        missing = [w for w in ("clock", "possessions", "events") if not d.get(w)]
        if missing:
            waits.append({"code": code[k], "missing": missing})
    # the games each row lies on, by code: from its manifest when it has one, else from the games it was given
    for row in report:
        keys = row.pop("_game_keys", None) or []
        items = manifests.get(row["set"], {}).get(row["part"])
        codes = {it["code"] for it in items} if items else {code[k] for k in keys}
        row["game_codes"] = sorted(codes)
        row["games"] = len(codes)
    return {"seed": seed, "selection": sel, "manifests": manifests, "report": report, "measured": measured,
            "waits": waits, "no_clock_map": no_state}


# ----------------------------------------------------------------------------------------------------- public summary
def public_summary(result, pool):
    """Aggregates only: no game key, no date, no video time."""
    sel = result["selection"]
    code = sel["codes"]
    role_of = {k: r for r, ks in sel["roles"].items() for k in ks}
    per_code = {}
    for k, c in sorted(code.items(), key=lambda kv: kv[1]):
        g = sel["by_key"][k]
        av = g.get("clock_availability")
        per_code[c] = {"role": role_of[k], "clock_map": av is not None,
                       "clock_availability_band": None if av is None else "below_0.70" if av < LOW_AVAILABILITY else "0.70_or_more"}
        if k in sel["added"]:
            per_code[c]["added_after_the_draw"] = True
            if g.get("assigned_role") == "training":
                per_code[c]["development"] = "training"
        if k in sel["same_game"]:
            per_code[c]["same_game_as"] = code[sel["same_game"][k]]
    hashes = {sid: manifest_hash(parts) for sid, parts in sorted(result["manifests"].items())}
    return {
        "seed": result["seed"],
        "pool": {"recordings": len(pool), "with_clock_map": sum(g.get("clock_availability") is not None for g in pool),
                 "with_possession_cut": sum((g.get("possessions_cut") or 0) > 0 for g in pool)},
        "games": {"per_code": per_code, "counts": {r: len(ks) for r, ks in sel["roles"].items()},
                  "held_out": len(sel["held_out"]), "single_item_only": len(sel["single_item"]),
                  "held_out_unlabelled": len(sel["held_out_unlabelled"]), "checks": sel["checks"]},
        "waits_for_pipeline_state": result["waits"],
        "measured_counts": result["measured"],
        "parts": result["report"],
        "totals": {"parts": len(result["report"]),
                   "drawn_or_census": sum(r["status"] in ("drawn", "census") for r in result["report"]),
                   "short": sum(1 for r in result["report"] if r.get("short")),
                   "after_p1": sum(r["status"] == AFTER_P1 for r in result["report"]),
                   "derived": sum(r["status"] == "derived" for r in result["report"])},
        "manifest_sha256": hashes,
        "reproducibility_hash": manifest_hash({"games": sel["roles"], "codes": code, "manifests": result["manifests"]}),
    }


# ----------------------------------------------------------------------------------------------------- synthetic pool
def synthetic_pool(seed=7, games=24):
    """A made-up pool with the shape of the real one. -> (pool rows, detail function). Used by the tests and --synthetic.

    Every fifth 2025-26 recording holds gold v0 items, the screen-tag game among them: as in the real pool, some of
    those recordings get a gold-v1 role and the others become interim games."""
    nets = ["Fox", "BTN", "Peacock", "CBS", "FS1", "ESPN"]
    rows = []
    for i in range(games):
        site = ("home", "home", "away", "neutral")[i % 4]
        rows.append({"key": f"S{i:02d}", "group": "b1g_plus_2025_26", "season": "2025-26", "season_index": i,
                     "site": site, "venue": "Home Arena" if site == "home" else f"Arena {i}", "network": nets[i % len(nets)],
                     "clock_availability": 0.55 if i in (3, 9, 14, 20) else round(0.72 + 0.2 * u(seed, "av", i), 3),
                     "possessions_cut": 120 + i, "screen_tags": 50 if i == 5 else 0, "jersey_pairing": None,
                     "gold_v0_items": 18 if i and i % 5 == 0 else 0, "duration_s": 4300.0 + 40 * i})
    for i in range(2):
        rows.append({"key": f"N{i}", "group": "b1g_plus_2026_27", "season": "2026-27", "season_index": i, "site": "home",
                     "venue": "Home Arena", "network": "BTN", "clock_availability": 0.84, "possessions_cut": 140,
                     "screen_tags": 0, "jersey_pairing": None, "duration_s": 4500.0})
    for i in range(2):
        rows.append({"key": f"T{i}", "group": "tournament_replays_2025_26", "season": "2025-26", "season_index": i,
                     "site": "neutral", "venue": f"Dome {i}", "network": "CBS", "clock_availability": None,
                     "possessions_cut": 0, "screen_tags": 0, "jersey_pairing": None, "duration_s": 5200.0})
    by_key = {r["key"]: r for r in rows}

    def detail(key):
        g = by_key[key]
        if g["clock_availability"] is None:
            return {"clock": None, "possessions": None, "events": None, "duration_s": g["duration_s"]}
        clock, poss, events = [], [], []
        t, G, n, total = 60, 0.0, 0, 0
        prev_result = None
        while G < 2400:
            per = 1 if G < 1200 else 2
            length = 6 + int(u(seed, key, "len", n) * 20)
            end = min(G + length, 1200.0 if per == 1 else 2400.0)
            r = u(seed, key, "res", n)
            result = "2" if r < 0.3 else "3" if r < 0.42 else "miss" if r < 0.78 else "TO" if r < 0.93 else "FT"
            msu = n % 2 == 0
            first = min(end, G + 2 + int(u(seed, key, "first", n) * 14))
            sec = lambda x: (1200 - x) if x <= 1200 else (2400 - x)  # noqa: E731
            mmss = lambda x: f"{int(sec(x)) // 60}:{int(sec(x)) % 60:02d}"  # noqa: E731
            steal = result == "TO" and u(seed, key, "steal", n) < 0.5
            text = {"2": "made Layup.", "3": "made Three Point Jumper.", "miss": "missed Jumper.",
                    "TO": "Turnover." + (" Steal." if steal else ""), "FT": "made Free Throw."}[result]
            detail_s = {"2": "made 2", "3": "made 3", "miss": "miss, defensive rebound", "TO": "turnover", "FT": "FT 2/2"}[result]
            poss.append({"id": f"{key}#{n:03d}", "n": n, "period": per, "start_G": G, "end_G": end, "start_v": t,
                         "end_v": t + int(end - G), "msu": msu, "result": result, "detail": detail_s, "conf": "high",
                         "oreb": 1 if u(seed, key, "oreb", n) < 0.15 else 0, "ft": result == "FT",
                         "score_start": f"{total // 2}-{total - total // 2}",
                         "lines": [[per, mmss(first), "A", text, ""], [per, mmss(end), "A", text, ""]]})
            base = {"period": per, "secondsRemaining": int(sec(end)), "isHomeTeam": msu, "homeScore": total // 2,
                    "awayScore": total - total // 2}
            pt = {"2": "LayUpShot", "3": "JumpShot", "miss": "JumpShot", "TO": "Lost Ball Turnover", "FT": "MadeFreeThrow"}[result]
            ev0 = dict(base, playType=pt, scoringPlay=result in ("2", "3", "FT"),
                       scoreValue={"2": 2, "3": 3}.get(result, 1 if result == "FT" else 0))
            if result in ("2", "3", "miss"):
                three = result == "3" or (result == "miss" and u(seed, key, "rng", n) < 0.4)
                ev0["shotInfo"] = {"range": "three_pointer" if three else "rim" if result == "2" else "jumper",
                                   "location": {"x": 1.0, "y": 1.0} if u(seed, key, "loc", n) < 0.8 else {},
                                   "shooter": {"id": int(u(seed, key, "who", n) * 8)}}
            events.append(ev0)
            if result == "miss":
                events.append(dict(base, playType="Defensive Rebound", isHomeTeam=not msu, scoringPlay=False, scoreValue=0))
            if result == "FT":
                events.append(dict(base, playType="PersonalFoul", isHomeTeam=not msu, scoringPlay=False, scoreValue=0))
                events.append(dict(base, playType="MadeFreeThrow", scoringPlay=True, scoreValue=1))
            if steal:
                events.append(dict(base, playType="Steal", isHomeTeam=not msu, scoringPlay=False, scoreValue=0))
            stop = result in ("TO", "FT") and not steal
            if stop and n % 3 == 0:
                events.append(dict(base, playType="Substitution", scoringPlay=False, scoreValue=0))
                events.append(dict(base, playType="Substitution", scoringPlay=False, scoreValue=0))
            if stop and n % 11 == 0:
                events.append(dict(base, playType="OfficialTVTimeOut", isHomeTeam=None, scoringPlay=False, scoreValue=0))
            hidden = u(seed, key, "hid", n) < (1 - g["clock_availability"])
            for s in range(int(end - G)):
                if not (hidden and 2 <= s < 2 + 1 + int(u(seed, key, "hl", n) * 8)):
                    clock.append([t + s, per, sec(G + s), G + s, total])
            t += int(end - G)
            if stop or end in (1200.0, 2400.0):
                for s in range(4 + int(u(seed, key, "dead", n) * 20)):
                    clock.append([t + s, per, sec(end), end, total])
                t += 4 + int(u(seed, key, "dead", n) * 20)
            total += {"2": 2, "3": 3, "FT": 2}.get(result, 0)
            G, n, prev_result = end, n + 1, result
            if end == 1200.0:
                t += 900
        del prev_result
        ev = normalise_plays(events, True)
        return {"clock": clock, "possessions": normalise_possessions(poss, ev), "events": ev, "duration_s": g["duration_s"]}
    return rows, detail


# ----------------------------------------------------------------------------------------------------- private loader
def private_data_present():
    return POOL_FILE.exists() and STATE_DIR.exists() and POSSESSIONS_FILE.exists()


def load_gold_v0_games(path=None):
    """-> {recording key: items} of the frozen gold v0 list (its column game). Private: counts leave, keys never do."""
    path = Path(path) if path else GOLD_V0_FILE
    out = {}
    if path.exists():
        with path.open(newline="") as f:
            for r in csv.DictReader(f):
                k = (r.get("game") or "").strip()
                if k:
                    out[k] = out.get(k, 0) + 1
    return out


def load_private_pool():
    """-> (pool rows, detail function) from the private pipeline state. Reads metadata, clock maps and play-by-play only."""
    raw = list(csv.DictReader(POOL_FILE.open()))
    v0 = load_gold_v0_games()
    text = POSSESSIONS_FILE.read_text()
    cut = {g["meta"]["key"]: g for g in json.loads(text[text.index("{"):text.rindex("}") + 1])["games"]}
    tags = {}
    if SCREEN_TAGS_FILE.exists():
        for t in json.loads(SCREEN_TAGS_FILE.read_text()).get("tags", []):
            tags[t["gk"]] = tags.get(t["gk"], 0) + 1
    rows, index = [], {}
    for r in raw:
        key = r["key"].rsplit(".", 1)[0] if r["key"].endswith((".webm", ".mp4")) else r["key"]
        group = "tournament_replays_2025_26" if r["season_type"] == "postseason" else \
            "exhibition_2026_27" if r["season_type"] == "exhibition" else \
            "b1g_plus_2025_26" if r["season"] == "2025-26" else "b1g_plus_2026_27"
        index[group] = index.get(group, -1) + 1
        rows.append({"key": key, "group": group, "season": r["season"], "season_index": index[group], "date": r["date"],
                     "site": r["site"], "venue": r["venue"] or f"venue of {key}", "network": r["broadcast"] or "B1G+",
                     "clock_availability": float(r["clock_availability"]) if r["clock_availability"] else None,
                     "possessions_cut": int(r["possessions_cut"] or 0) if key in cut else 0,
                     "screen_tags": tags.get(key, 0), "jersey_pairing": None, "gold_v0_items": v0.get(key, 0),
                     "duration_s": float(r["duration_s"]) if r["duration_s"] else None})
    # recordings added after the draw of 2 Dec 2026, each with the role the owner gave it (core game_pool.selection_rule)
    if ADDED_FILE.exists():
        with ADDED_FILE.open(newline="") as f:
            for i, r in enumerate(csv.DictReader(f)):
                rows.append({"key": r["key"], "group": "added_after_the_draw", "season": r["season"], "season_index": None,
                             "date": r["date"], "site": r["site"], "venue": r["venue"] or f"venue of {r['key']}",
                             "network": r["broadcast"] or "unknown", "clock_availability": None, "possessions_cut": 0,
                             "screen_tags": 0, "jersey_pairing": None, "gold_v0_items": v0.get(r["key"], 0),
                             "duration_s": float(r["duration_s"]) if r["duration_s"] else None,
                             "assigned_role": r["assigned_role"], "same_game_as": r["same_game_as"] or None,
                             "added_order": i})
    by_key = {r["key"]: r for r in rows}
    lost = sorted(set(v0) - set(by_key))
    if lost:   # a gold v0 game the pool file does not hold could be recorded again and slip into the development pool
        raise ValueError(f"{len(lost)} game(s) of the gold v0 file are not in the pool file: the register would miss them")

    def find_plays(row):
        st = STATE_DIR / row["key"] / "state.json"
        if st.exists():
            s = json.loads(st.read_text())
            pf = s.get("plays_file")
            if pf and Path(pf).exists():
                return json.loads(Path(pf).read_text()), s.get("home") == "Michigan State"
        for f in sorted(CBBD_DIR.glob("*/*plays_game*.json")):
            plays = json.loads(f.read_text())
            if plays and abs(_days(plays[0]["gameStartDate"][:10]) - _days(row["date"])) <= 1:
                home = next((p["team"] for p in plays if p.get("isHomeTeam")), None)
                return plays, home == "Michigan State"
        return None, None

    def detail(key):
        row = by_key[key]
        out = {"clock": None, "possessions": None, "events": None, "duration_s": row["duration_s"]}
        al = STATE_DIR / key / "align.json"
        if al.exists():
            out["clock"] = json.loads(al.read_text())["samples"]
        plays, msu_home = find_plays(row)
        if plays:
            out["events"] = normalise_plays(plays, msu_home)
        if key in cut:
            out["possessions"] = normalise_possessions(cut[key]["possessions"], out["events"])
        return out
    return rows, detail


def _days(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return y * 372 + m * 31 + d


def write_private(result):
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    sel = result["selection"]
    (MANIFEST_DIR / "games.json").write_text(json.dumps(
        {"seed": result["seed"], "codes": sel["codes"], "roles": sel["roles"],
         "held_out": sel["held_out"], "coded": sel["coded"], "gold_v0": sel["gold_v0"],
         "added": sel["added"], "same_game": sel["same_game"],
         "single_item": sel["single_item"],
         "development_holdout": sel["development_holdout"], "development_training": sel["development_training"],
         "held_out_unlabelled": sel["held_out_unlabelled"], "checks": sel["checks"],
         "strata": {k: {f: g.get(f) for f in ("site", "venue", "network", "season", "clock_availability", "date")}
                    for k, g in sel["by_key"].items()}}, indent=1))
    for sid, parts in result["manifests"].items():
        (MANIFEST_DIR / f"{sid}.json").write_text(json.dumps(
            {"set": sid, "seed": result["seed"], "sha256": manifest_hash(parts), "parts": parts}, indent=0))


def leak_check(text, register):
    """Which games a clip, training or bake-off manifest names, by class. Game level: a clip of a held-out game is a
    leak wherever it lies in the game (the build rule: games are split once, by game).

    text: the manifest as text (any format that writes the recording names). register: the private games.json
    ({codes, roles, held_out, gold_v0, development_holdout}). Keys are never returned: every game is named by its
    code. held_out = gold games the manifest names (a leak for any use): the coded games of gold-v1 and the interim
    games, which hold the frozen gold v0; development_holdout = holdout games of the development pool (allowed for
    judging a pass mark, a leak for training or tuning); development_training = free.

    A game is held out when the register says so in any of four ways (its role, the held_out list, the gold_v0
    list, or same_game: it is another recording of a game that is held out), so a register in which a gold game
    was filed under development still reports the leak. A held-out recording that shows the game of another
    code names that code (same_game_as): the leak is on that game, whichever recording the clip was cut from.
    """
    role_of = {k: r for r, ks in register["roles"].items() for k in ks}
    dev_hold = set(register.get("development_holdout", []))
    same = register.get("same_game") or {}
    gold = set(register.get("held_out", [])) | set(register.get("gold_v0", [])) \
        | {k for k, r in role_of.items() if r != "development"}
    gold |= {k for k, v in same.items() if v in gold}
    out = {"held_out": [], "development_holdout": [], "development_training": []}
    for k in sorted(gold | set(role_of), key=lambda k: register["codes"].get(k, "zz" + k)):
        if k not in text:
            continue
        c = register["codes"].get(k)
        if k in gold:
            role = role_of.get(k, "held_out")
            row = {"code": c, "role": "interim" if role == "development" else role}
            if k in same:
                row["same_game_as"] = register["codes"].get(same[k])
            out["held_out"].append(row)
        else:
            out["development_holdout" if k in dev_hold else "development_training"].append(c)
    out["leak"] = bool(out["held_out"])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", action="store_true", help="private pool -> private manifests and the public summary")
    ap.add_argument("--synthetic", action="store_true", help="build on the synthetic pool and print its hash")
    ap.add_argument("--leak-check", metavar="FILE", help="a private manifest that names recordings; prints codes only")
    a = ap.parse_args(argv)
    if a.leak_check:
        reg = MANIFEST_DIR / "games.json"
        if not reg.exists():
            print("the private register is not on this machine: run --build first")
            return 2
        res = leak_check(Path(a.leak_check).read_text(errors="ignore"), json.loads(reg.read_text()))
        print(json.dumps(res))
        return 1 if res["leak"] else 0
    core, sets = gllib.load_core(), gllib.load_sets()
    if a.synthetic or not a.build:
        pool, detail = synthetic_pool()
        res = build(pool, detail, core, sets)
        print(public_summary(res, pool)["reproducibility_hash"])
        return 0
    if not private_data_present():
        print("the private pool is not on this machine: nothing built")
        return 1
    pool, detail = load_private_pool()
    res = build(pool, detail, core, sets)
    write_private(res)
    summary = public_summary(res, pool)
    spool, sdetail = synthetic_pool()
    summary["synthetic_reproducibility_hash"] = public_summary(build(spool, sdetail, core, sets), spool)["reproducibility_hash"]
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULT_FILE.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    t = summary["totals"]
    print(f"{t['parts']} parts; {t['drawn_or_census']} drawn or census; {t['short']} short; {t['after_p1']} after P1; "
          f"hash {summary['reproducibility_hash'][:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
