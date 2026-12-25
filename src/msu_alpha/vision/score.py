"""Scorer of the vision stream: tiers, game guard, read log and the court error in metres (decision record 06).

Why: until now no vision number said how far it had been checked, and the only registration check was a line cost that
passed a fit 125 px off. Every number this module reports carries one of five tiers, the games it read (training games
only, unless a holdout read is asked for by name and logged; gold games never) and a court error measured against
clicked points in metres. A report line that claims more than its games allow is refused here, not in a review.

The court frame is the one of court.py (metres, origin under the near rim). Clicked names follow the anchor page:
FT_end_A/B, FT_circle_top, Arc_axis, Base_corner_A/B. Which lane side the clicker called A is unknown for the two free-throw
ends and, separately, for the two baseline corners; resolve_names() settles the two pairs independently.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from . import court

# ------------------------------------------------------------------------------------------------------------- tiers
TIERS = ("computable", "checked", "measured-dev", "validated", "gold-confirmed")  # lowest first; the order is the rank
ANALYTICS_FROM = "validated"       # only this tier and the ones above it feed analytics
DEFAULT_TIER = "computable"        # a catalogue entry without a tier has shown nothing yet


def tier_rank(tier: str) -> int:
    """Position of a tier in TIERS (0 = computable). An unknown name is an error, never a silent lowest tier."""
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier!r}; the tiers are {', '.join(TIERS)}")
    return TIERS.index(tier)


def feeds_analytics(tier: str) -> bool:
    """True from ANALYTICS_FROM upward: only validated and gold-confirmed numbers feed analytics (record 06)."""
    return tier_rank(tier) >= tier_rank(ANALYTICS_FROM)


def catalogue_tiers(catalogue: list[dict] | None = None) -> dict:
    """Count the parameters of the catalogue per tier, plus the highest tier present. An entry without a `tier` counts as
    computable, so this works before and after the field is added to params.catalogue()."""
    if catalogue is None:
        from . import params
        catalogue = params.catalogue()
    counts = {t: 0 for t in TIERS}
    for entry in catalogue:
        counts[TIERS[tier_rank(entry.get("tier", DEFAULT_TIER))]] += 1
    top = max((t for t in TIERS if counts[t]), key=tier_rank, default=DEFAULT_TIER)
    return {"n": len(catalogue), "per_tier": counts, "highest": top, "feeding_analytics": sum(counts[t] for t in TIERS if feeds_analytics(t))}


# -------------------------------------------------------------------------------------------- game guard and read log
GOLD_CONFIG = Path(__file__).resolve().parents[3] / "config" / "gold_v1" / "core.yaml"
READ_LOG = Path.home() / "MSU-Alpha-3-private" / "work" / "build_2026-12-25" / "score" / "read_log.jsonl"  # private, append-only
PRIOR_READS = {"G25": 2, "G26": 2}  # reads made before this log existed (record 06: "G25 and G26 have been read twice"); both are spent


class GameRefused(PermissionError):
    """A game the scorer may not read: a gold game, an unknown code, or a holdout game without a stated reason."""


def game_sets(path: Path = GOLD_CONFIG) -> dict[str, frozenset[str]]:
    """Game codes per set, read from game_pool.roles of the gold pack: training and holdout are the two halves of the
    development pool; gold is every code with any other role (core, hold, extra, light, source tier, interim, frame-rate
    tier), i.e. the whole held-out register."""
    roles = yaml.safe_load(Path(path).read_text())["game_pool"]["roles"]
    dev = roles["development"]
    holdout = frozenset(dev["holdout_codes"])
    training = frozenset(dev["codes"]) - holdout
    gold = frozenset(c for name, r in roles.items() if name != "development" for c in r["codes"])
    if (training | holdout) & gold or not training or not holdout <= frozenset(dev["codes"]):
        raise ValueError(f"{path}: a development game also has a gold role, a holdout code is no development game, or there is no training game")
    return {"training": training, "holdout": holdout, "gold": gold}


def game_set(game: str, sets: dict | None = None) -> str:
    """'training', 'holdout', 'gold' or 'unknown' for one game code."""
    sets = sets or game_sets()
    return next((name for name in ("training", "holdout", "gold") if game in sets[name]), "unknown")


def read_counts(log: Path = READ_LOG) -> dict[str, int]:
    """Reads per game code: the rows of the log plus PRIOR_READS, the reads made before the log existed (0 reads = the
    game is absent)."""
    counts: dict[str, int] = dict(PRIOR_READS)
    if Path(log).exists():
        for row in map(json.loads, filter(None, Path(log).read_text().splitlines())):
            counts[row["game"]] = counts.get(row["game"], 0) + 1
    return counts


def guard(games: list[str], what: str, holdout_flag: str | None = None, log: Path = READ_LOG, sets: dict | None = None) -> dict[str, int]:
    """Allow a read of `games` or raise GameRefused, and append one log row per game read. Returns the read count of each game
    after this read.

    Training games pass. A code that is not a string is refused like an unknown one. A holdout game (G25-G29) passes only with `holdout_flag`, a written reason of at least 10 characters
    that goes into the log; a gold game and an unknown code never pass, whatever the flag. The check covers the whole list
    before anything is logged, so a refused call leaves no read behind."""
    sets = sets or game_sets()
    if not games or not what.strip():
        raise ValueError("guard needs at least one game and a description of the read")
    flag = (holdout_flag or "").strip() if isinstance(holdout_flag, str) else ""
    if holdout_flag is not None and len(flag) < 10:
        raise GameRefused("the holdout flag is the logged reason of the read: a sentence, not a switch")
    kinds = {g: game_set(g, sets) if isinstance(g, str) else "unknown" for g in games}
    for g, kind in kinds.items():
        if kind == "unknown" or not re.fullmatch(r"G\d{2}", g):
            raise GameRefused(f"{g!r} is in no game set of the gold pack; the scorer reads known training games only")
        if kind == "gold":
            raise GameRefused(f"{g} is a gold game; the scorer never reads gold")
        if kind == "holdout" and not flag:
            raise GameRefused(f"{g} is a holdout game; a read needs holdout_flag (the reason, which is logged)")
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with log.open("a") as fh:
        for g in dict.fromkeys(games):
            fh.write(json.dumps({"utc": now, "game": g, "set": kinds[g], "what": what.strip(), "holdout_flag": flag if kinds[g] == "holdout" else None}) + "\n")
    counts = read_counts(log)
    return {g: counts[g] for g in dict.fromkeys(games)}


def tier_ceiling(games: list[str], sets: dict | None = None) -> str:
    """The highest tier a number read on these games can carry: measured-dev as soon as one training game is in it (tuning
    happens there), validated on holdout games alone. Gold-confirmed is out of this scorer's reach: it never reads gold."""
    sets = sets or game_sets()
    kinds = {game_set(g, sets) for g in games}
    if not games or kinds - {"training", "holdout"}:
        raise GameRefused(f"no tier for games {sorted(games)}: sets {sorted(kinds)}")
    return "validated" if kinds == {"holdout"} else "measured-dev"


def report_line(name: str, value: float | None, unit: str, tier: str, n: int, games: list[str], view_class: str, coverage: float,
                read_count: int, interval: list[float] | None = None, note: str = "", sets: dict | None = None) -> dict:
    """One line of a validation report: value, unit, tier, interval, n, games, view class, coverage and read count (record 06).
    Refused when the tier is above what the games allow, the value is not a finite number, the coverage is not a share, n
    is negative, or a validated line rests on more than one read of a game (validated = one logged holdout read; a game
    read before, like G25 and G26, is spent)."""
    if tier_rank(tier) > tier_rank(tier_ceiling(games, sets)):
        raise ValueError(f"{name}: tier {tier} is above {tier_ceiling(games, sets)}, the ceiling of games {sorted(games)}")
    if not (0.0 <= coverage <= 1.0) or n < 0 or read_count < 1 or not unit:
        raise ValueError(f"{name}: coverage must be a share, n at least 0, the unit named and the read logged (read_count >= 1)")
    if value is not None and not np.isfinite(value):
        raise ValueError(f"{name}: the value is not a finite number; report None with n = 0 when nothing was measured")
    if tier_rank(tier) >= tier_rank("validated") and read_count != 1:
        raise ValueError(f"{name}: tier {tier} needs exactly one read of its games, got read_count {read_count}")
    return {"name": name, "value": None if value is None else round(float(value), 4), "unit": unit, "tier": tier,
            "interval": None if interval is None else [round(float(v), 4) for v in interval], "n": int(n), "games": sorted(games),
            "view_class": view_class, "coverage": round(float(coverage), 4), "read_count": int(read_count), "note": note}


# -------------------------------------------------------------------------------------------- court error in metres
PAIRS = (("FT_end_A", "FT_end_B"), ("Base_corner_A", "Base_corner_B"))
MIN_POINTS_LOO = 6      # leave-one-out on 5 points is an exact 4-point fit: no residual left to check it (record 06)
MIN_POINTS_FIT = 5      # a 4-point homography passes through its points; its in-sample error is 0 by construction
RESOLVE_RATIO = 3.0     # the wrong naming must fit at least this many times worse (reprojection RMS) to count as resolved


def tight_below_m() -> float:
    """View-class border: a picture that shows less than one half-court length across its middle row is "tight"."""
    c = court.court_block()
    return float(c["division_line_centre_y_m"] - c["end_line_y_m"])


def court_points(ft_sign: int = 1, base_sign: int = 1) -> dict[str, tuple[float, float]]:
    """Court metres of the six clickable names at the near basket. ft_sign and base_sign say on which lane side the
    clicker's "A" lies for the free-throw ends and for the baseline corners; the two are independent."""
    c = court.court_block()
    lw, e0, ft = c["lane_half_width_m"], c["end_line_y_m"], c["free_throw_line_far_edge_y_m"]
    return {"FT_end_A": (-ft_sign * lw, ft), "FT_end_B": (ft_sign * lw, ft), "FT_circle_top": (0.0, ft + lw), "Arc_axis": (0.0, c["three_point_arc_m"]),
            "Base_corner_A": (-base_sign * lw, e0), "Base_corner_B": (base_sign * lw, e0)}


def reprojection_rms_px(court_pts: np.ndarray, img_pts: np.ndarray) -> float:
    """RMS pixel distance between the clicks and the court points projected through the homography fitted to all of them."""
    H = court.fit_h(court_pts, img_pts)
    return float(np.sqrt((np.linalg.norm(court.apply_h(H, court_pts) - img_pts, axis=1) ** 2).mean()))


def resolve_names(clicks: dict[str, tuple[float, float]]) -> dict:
    """Court points for one frame's named clicks, with the A/B naming of the two pairs resolved independently.

    Mirroring the whole lane (both pairs swapped together) and choosing the near or the far basket are isometries of the
    court: they change neither the fit residual nor any distance in metres, so only the RELATIVE naming of the free-throw
    pair against the corner pair matters. Both relative namings are fitted; the one with the lower reprojection RMS wins,
    and the frame counts as resolved only when the other is at least RESOLVE_RATIO times worse (5 or more points), or when
    the frame holds points of one pair only (the naming is then a mirror and cannot matter). Returns names, court (N x 2 m),
    img (N x 2 px), relative (+1 same side, -1 opposite, 0 not needed), rms_px (chosen, other) and resolved."""
    table = court_points()
    names = [k for k in clicks if k in table]
    img = np.array([clicks[k] for k in names], float).reshape(-1, 2)
    both = all(any(k in names for k in pair) for pair in PAIRS)
    out = {"names": names, "img": img, "relative": 0, "rms_px": (None, None), "resolved": not both}
    if not both or len(names) < 4:
        out["court"] = np.array([table[k] for k in names], float).reshape(-1, 2)
        out["resolved"] = out["resolved"] and len(names) >= 4
        return out
    cand = {rel: np.array([court_points(1, rel)[k] for k in names], float) for rel in (1, -1)}
    rms = {rel: reprojection_rms_px(c, img) for rel, c in cand.items()}
    best = min(rms, key=rms.get)
    out.update(court=cand[best], relative=best, rms_px=(rms[best], rms[-best]),
               resolved=len(names) >= MIN_POINTS_FIT and rms[-best] >= RESOLVE_RATIO * max(rms[best], 1e-9))
    return out


def court_error_m(H: np.ndarray, img_pts: np.ndarray, court_pts: np.ndarray) -> np.ndarray:
    """Distance in metres between each click back-projected to the floor through H (court -> image) and its court point."""
    return np.linalg.norm(court.apply_h(np.linalg.inv(H), np.asarray(img_pts, float)) - np.asarray(court_pts, float), axis=1)


def loo_error_m(court_pts: np.ndarray, img_pts: np.ndarray, shift_m: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """Leave-one-out court error in metres: each click is back-projected through the homography fitted to the others
    (moved by shift_m first, to inject a known error). Frames with fewer than MIN_POINTS_LOO points are refused: with 5
    points every fold is an exact 4-point fit."""
    court_pts, img_pts = np.asarray(court_pts, float), np.asarray(img_pts, float)
    if len(court_pts) < MIN_POINTS_LOO:
        raise ValueError(f"leave-one-out needs {MIN_POINTS_LOO} or more points, got {len(court_pts)}")
    keep = ~np.eye(len(court_pts), dtype=bool)
    return np.array([court_error_m(shift_h(court.fit_h(court_pts[k], img_pts[k]), *shift_m), img_pts[i:i + 1], court_pts[i:i + 1])[0] for i, k in enumerate(keep)])


def shift_h(H: np.ndarray, dx_m: float, dy_m: float) -> np.ndarray:
    """The registration H with the court moved by (dx, dy) metres: every back-projected point lands that far off. Used to
    inject a known error and see that the scorer reports it."""
    return H @ np.array([[1.0, 0.0, -dx_m], [0.0, 1.0, -dy_m], [0.0, 0.0, 1.0]])


def view_class(H: np.ndarray, shape: tuple[int, int]) -> str:
    """'tight' or 'wide' from the court metres seen across the middle row of the picture (shape = height, width)."""
    h, w = shape
    ends = court.apply_h(np.linalg.inv(H), np.array([[0.0, h / 2], [float(w), h / 2]]))
    return "tight" if float(np.linalg.norm(ends[1] - ends[0])) < tight_below_m() else "wide"


def median_interval(groups: list[np.ndarray], n_boot: int = 2000, seed: int = 0, min_groups: int = 6) -> list[float] | None:
    """95 % percentile interval of the pooled median, resampling whole groups (frames share one registration, so points of a
    frame are not independent). None below min_groups groups: an interval from a handful of frames would claim too much."""
    groups = [np.asarray(g, float) for g in groups if len(g)]
    if len(groups) < min_groups:
        return None
    rng = np.random.default_rng(seed)
    meds = [np.median(np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])) for _ in range(n_boot)]
    return [float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))]
