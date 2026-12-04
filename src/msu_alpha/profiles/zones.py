"""Court regions of a shot location, read from config/named_spots.yaml (the court_region partition).

This module redefines no spot: it compiles the expressions of the pack. src/ never imports from tools/, so the
few lines that evaluate an expression live here; tests/profiles/test_zones.py holds them equal to the reference
evaluator (tools/specgen/named_spots/spotlib.py) on a grid and on random points.
"""
from __future__ import annotations

import ast
import math
from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
NAMED_SPOTS = REPO / "config" / "named_spots.yaml"
LAYER = "zone_scheme:court_region"
TENTH_FOOT_M = 0.03048          # the feed gives x 0..940 and y 0..500 in tenths of a foot
RIM_FROM_END = 52.5             # rim centre, tenths of a foot from the end line
HALF_X = 470.0
MID_Y = 250.0
MAX_ABS_M = 100.0

_OK_NODES = (ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.IfExp, ast.Call, ast.Name,
             ast.Constant, ast.Load, ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd, ast.Add, ast.Sub, ast.Mult,
             ast.Div, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
_POINT_NAMES = {"x", "y", "ax", "r", "t", "m"}


def feed_to_rim_frame(X, Y):
    """Feed location -> (x, y) in metres in the attacked-rim frame. The attacked basket is the nearer one; the
    feed's y runs toward the attacker's left (checked against video on 20 Oct 2026, tools/specgen/named_spots/
    cbbd_check.py), so +x is the attacker's right at both ends."""
    if X is None or Y is None:
        return None
    X, Y = float(X), float(Y)
    if X < HALF_X:
        return (MID_Y - Y) * TENTH_FOOT_M, (X - RIM_FROM_END) * TENTH_FOOT_M
    return (Y - MID_Y) * TENTH_FOOT_M, (2 * HALF_X - RIM_FROM_END - X) * TENTH_FOOT_M


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) <= MAX_ABS_M


class CourtRegions:
    """The court_region partition: label(x, y) gives exactly one region id (with _left or _right where mirrored)."""

    def __init__(self, path=NAMED_SPOTS):
        doc = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        self.version = str(doc["version"])
        self.C = {k: float(v) for k, v in doc["constants"].items() if isinstance(v, (int, float))}
        C = self.C

        def is_three(x, y):
            return abs(x) > C["CORNER_X"] if y <= C["BREAK_Y"] else math.hypot(x, y) > C["ARC_R"]

        self._base = dict(abs=abs, min=min, max=max, hypot=math.hypot, atan2=math.atan2, degrees=math.degrees,
                          sqrt=math.sqrt, floor=math.floor, is_three=is_three, **C)
        self.is_three = is_three
        self.entries = []
        for e in doc["entries"]:
            if e.get("layer") != LAYER or not e.get("partition") or not e.get("expr"):
                continue
            self.entries.append((e["id"], e.get("side", "n/a"), bool(e.get("oob_ok")), self._compile(e["expr"], e["id"])))
        if not self.entries:
            raise ValueError("no court_region partition in the named-spots pack")
        self.ids = self._all_ids()

    def _compile(self, src, name):
        tree = ast.parse(src, mode="eval")
        for n in ast.walk(tree):
            if not isinstance(n, _OK_NODES):
                raise ValueError(f"{name}: disallowed syntax {type(n).__name__}")
            if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in self._base):
                raise ValueError(f"{name}: call to a function outside the list")
            if isinstance(n, ast.Name) and n.id not in self._base and n.id not in _POINT_NAMES:
                raise ValueError(f"{name}: a court region may only use the point itself, not {n.id!r}")
            if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
                raise ValueError(f"{name}: only numbers")
        return compile(tree, name, "eval")

    def _all_ids(self):
        out = []
        for rid, side, _, _ in self.entries:
            out += [f"{rid}_right", f"{rid}_left"] if side == "mirrored" else [rid]
        return sorted(out)

    def _env(self, x, y):
        m = math.degrees(math.atan2(y, abs(x))) if (x or y) else 90.0
        t = math.degrees(math.atan2(y, x)) if (x or y) else 90.0
        return dict(self._base, x=x, y=y, ax=abs(x), r=math.hypot(x, y), t=t, m=m)

    def labels(self, x, y) -> list:
        if not _finite(x) or not _finite(y):
            return ["unknown"]
        C, out = self.C, []
        inb = abs(x) < C["SIDE_X"] and C["END_Y"] < y < C["FAR_END_Y"]
        for rid, side, oob_ok, code in self.entries:
            if not oob_ok and not inb:
                continue
            if side == "mirrored":
                xs, name = (x, f"{rid}_right") if x >= 0 else (-x, f"{rid}_left")
                if eval(code, {"__builtins__": {}}, self._env(xs, y)):
                    out.append(name)
            elif eval(code, {"__builtins__": {}}, self._env(x, y)):
                out.append(rid)
        return out

    def label(self, x, y) -> str:
        labs = self.labels(x, y)
        if len(labs) != 1:
            raise ValueError(f"the court_region partition gave {len(labs)} labels at ({x}, {y})")
        return labs[0]

    def label_feed(self, X, Y) -> str:
        p = feed_to_rim_frame(X, Y)
        return "no_location" if p is None else self.label(*p)


@lru_cache(maxsize=2)
def court_regions(path=str(NAMED_SPOTS)) -> CourtRegions:
    return CourtRegions(path)
