"""Games of one set of the split as arrays: grid rows, and one line of facts per game.

A GameSet holds no game id and no name: a game is a position, with its code for reports. The set of every game
is checked against the private register before a row of it is read: a game the register does not hold, or holds
in another set, is refused (rule E-SPLIT-1, point 6).

Building a set folds every game with the production fold (src/msu_alpha/state) and cuts the grid
(predict.features). The private cache keeps the arrays of a set under <private root>/product/wp/.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from msu_alpha.lake import held, keys, paths, split
from msu_alpha.predict import features as F, market

SETS = ("development", "held_out")
CODE_FILES = ("src/msu_alpha/predict/features.py", "src/msu_alpha/predict/dataset.py",
              "src/msu_alpha/predict/market.py") + tuple(
    f"src/msu_alpha/state/{n}.py" for n in ("adapter", "machine", "typer", "fold", "possessions", "gate"))
CONFIG_FILES = ("config/state_machine.yaml", "config/invariants.yaml", "config/data_platform.yaml")
PER_GAME = ("y_home", "expected_margin", "home_site", "day", "season", "p_moneyline", "n_periods", "spread_open")


class SetError(PermissionError):
    """A game is not in the set that was asked for."""


@dataclass
class GameSet:
    which: str
    rows: np.ndarray            # (N, len(features.COLUMNS))
    game: np.ndarray            # (N,) position of the game of each row
    y_home: np.ndarray          # (G,) 1 when the home side won
    expected_margin: np.ndarray  # (G,) minus the closing home spread; NaN without a line
    home_site: np.ndarray       # (G,) 1 at the home side's site, 0 at a neutral site
    day: np.ndarray             # (G,) start date as a day number (date.toordinal)
    season: np.ndarray          # (G,) season as the source numbers it (2026 = 2025-26)
    p_moneyline: np.ndarray     # (G,) de-vigged closing moneyline probability; NaN when not held
    n_periods: np.ndarray       # (G,)
    spread_open: np.ndarray     # (G,) opening home spread; NaN when not held
    codes: list                 # (G,) game codes, for reports only

    @property
    def n_games(self) -> int:
        return len(self.y_home)

    def col(self, name: str) -> np.ndarray:
        return self.rows[:, F.COLUMNS.index(name)]

    def per_row(self, name: str) -> np.ndarray:
        return getattr(self, name)[self.game]

    def take(self, games) -> "GameSet":
        """The sub-set of the given game positions (a boolean mask or positions), re-numbered from 0."""
        idx = np.flatnonzero(games) if np.asarray(games).dtype == bool else np.asarray(games, dtype=int)
        new = np.full(self.n_games, -1)
        new[idx] = np.arange(len(idx))
        keep = new[self.game] >= 0
        return GameSet(self.which, self.rows[keep], new[self.game][keep],
                       *(getattr(self, n)[idx] for n in PER_GAME), [self.codes[i] for i in idx])


def code_version(repo=paths.REPO) -> str:
    return keys.det_id("cv", [[f, keys.file_sha256(Path(repo) / f)] for f in CODE_FILES + CONFIG_FILES])


def day_of(record) -> int:
    return dt.date.fromisoformat(str(record["startDate"])[:10]).toordinal()


def game_facts(record: dict, line: dict | None) -> dict:
    """The per-game line of a GameSet from a game record of the source and its line (or None)."""
    nan = float("nan")
    return {"y_home": float(record["homePoints"] > record["awayPoints"]),
            "expected_margin": nan if line is None else market.spread_to_margin(line["spread"]),
            "home_site": 0.0 if record.get("neutralSite") else 1.0, "day": float(day_of(record)),
            "season": float(record["season"]),
            "p_moneyline": nan if line is None or line.get("p_moneyline") is None else line["p_moneyline"],
            "spread_open": nan if line is None or line.get("spread_open") is None else line["spread_open"]}


def assemble(which: str, grids: list, facts: list, codes: list) -> GameSet:
    """A GameSet from per-game grids and per-game facts (the output of game_facts plus n_periods)."""
    keep = [i for i, g in enumerate(grids) if len(g)]
    rows = np.vstack([grids[i] for i in keep]) if keep else np.zeros((0, len(F.COLUMNS)))
    game = np.concatenate([np.full(len(grids[i]), k) for k, i in enumerate(keep)]) if keep else np.zeros(0, int)
    per = {n: np.array([facts[i][n] for i in keep], dtype=float) for n in PER_GAME}
    return GameSet(which, rows, game.astype(int), *(per[n] for n in PER_GAME), [codes[i] for i in keep])


_CTX = {}


def _one(job):
    """One game: fold, gate, grid. Runs in a worker process. -> (grid or None, n_periods, reason)."""
    from msu_alpha import state as S

    path, record = job
    if "m" not in _CTX:
        _CTX["m"] = (S.load_machine(), S.load_gate_params())
    machine, params = _CTX["m"]
    try:
        plays = json.loads(Path(path).read_text(encoding="utf-8"))
        f = S.fold_game(S.neutral_game(record), plays, machine)
        if not S.passes_gate(S.game_gate(f, params)):
            return None, 0, "gate"
        g = F.grid_of_fold(f, machine, plays)
        return g, int(g[:, 0].max()), None
    except Exception as e:                                   # counted and reported, never hidden
        return None, 0, type(e).__name__


def games_of_set(which: str, register=None, games=None, records=None) -> list:
    """[(HeldGame, record)] of one set, in code order. Refuses any other value of `which`."""
    if which not in SETS:
        raise SetError(f"a set is one of {SETS}")
    register = register or split.load()
    wanted = set(split.games_of(register, which))
    games = games if games is not None else held.discover()
    records = records if records is not None else held.load_records()
    out = []
    for g in games:
        if (g.source, str(g.source_game_id)) in wanted:
            rec = records.get(g.source_game_id)
            if held.is_final(rec):
                out.append((g, rec))
    return out


def build(which: str, workers: int = 2, register=None, limit=None) -> tuple:
    """Fold every game of one set and cut its grid. -> (GameSet, {reason: games left out})."""
    register = register or split.load()
    pairs = games_of_set(which, register)[:limit]
    for g, _ in pairs:                                       # the caller refuses: checked again, game by game
        if split.set_of(register, g.source, g.source_game_id) != which:
            raise SetError("a game of another set was listed")
    lines = market.closing_lines()
    jobs = [(g.pulls[-1], rec) for g, rec in pairs]
    if workers > 1 and len(jobs) > 8:
        import multiprocessing as mp

        with mp.get_context("spawn").Pool(min(workers, 2)) as pool:
            res = pool.map(_one, jobs, chunksize=16)
    else:
        res = [_one(j) for j in jobs]
    grids, facts, codes, left = [], [], [], {}
    for (g, rec), (grid, n_periods, reason) in zip(pairs, res):
        if grid is None or not len(grid):
            left[reason or "empty"] = left.get(reason or "empty", 0) + 1
            continue
        grids.append(grid)
        facts.append(dict(game_facts(rec, lines.get(g.source_game_id)), n_periods=float(n_periods)))
        codes.append(g.code)
    return assemble(which, grids, facts, codes), left


def cache_path(which: str) -> Path:
    return paths.product_root() / "wp" / f"grid_{which}.npz"


def save(gs: GameSet, left: dict, register_sha: str) -> Path:
    path = paths.ensure_private(cache_path(gs.which))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.stem}.tmp.npz")          # numpy adds no suffix when the name ends in .npz
    np.savez_compressed(tmp, rows=gs.rows, game=gs.game, codes=np.array(gs.codes),
                        meta=np.array(json.dumps({"which": gs.which, "code_version": code_version(),
                                                  "register_sha256": register_sha, "left_out": left})),
                        **{n: getattr(gs, n) for n in PER_GAME})
    tmp.replace(path)
    return path


def load(which: str, register_sha: str | None = None) -> tuple | None:
    """(GameSet, left out) from the private cache; None when it is absent or was made by other code or another
    register."""
    path = cache_path(which)
    if not path.exists():
        return None
    z = np.load(path, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    if meta["which"] != which or meta["code_version"] != code_version():
        return None
    if register_sha is not None and meta["register_sha256"] != register_sha:
        return None
    gs = GameSet(which, z["rows"], z["game"], *(z[n] for n in PER_GAME), [str(c) for c in z["codes"]])
    return gs, meta["left_out"]
