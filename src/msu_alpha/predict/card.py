"""The model card of a win-probability model (R-PR-16): data, period, features by metric id, walk-forward and
held-out scores, known failures. Every stored prediction carries the model version, and the version resolves to
its card: <private root>/product/wp/models/<version>.json holds the model and the card together.

A card holds aggregates and game counts only. It holds no game id, no code list and no name.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from msu_alpha.lake import paths
from msu_alpha.predict import market, model as M

OUTPUT_METRIC_ID = "M-SIT-055"                 # In-game win probability
SCORE_METRIC_IDS = {"brier": "M-MKT-088", "log_loss": "M-MKT-087", "ece": "M-MKT-091"}
# What each feature reads, by registry id (config/metrics.yaml). The side with the ball has no registry entry:
# it is the state dimension possession_team of config/state_machine.yaml.
FEATURE_SOURCES = {
    "margin_r": ["M-SIT-002", "M-SIT-001"], "margin": ["M-SIT-002"],
    "line_r": ["M-MKT-027", "M-SIT-001"], "line": ["M-MKT-027"],
    "poss_r": ["state dimension possession_team", "M-SIT-001"],
    "bonus_r": ["M-FOUL-011", "M-SIT-001"], "timeouts_r": ["M-COACH-002", "M-SIT-001"],
    "home_noline_r": ["games.neutral_site", "M-MKT-027 (absent)", "M-SIT-001"],
    "home_noline": ["games.neutral_site", "M-MKT-027 (absent)"],
}
KNOWN_FAILURES = (
    "A game without a closing line gets a home-site term in place of the line. Such games are mostly games against "
    "teams outside Division I; the model is weakest there and the scores are reported apart.",
    "The band is the parameter uncertainty of the fit (95 %, games as clusters). It is not a prediction interval.",
    "The state comes from play-by-play alone: a side with the ball of `none`, a wrong team-foul count or a wrong "
    "timeout count in the fold goes straight into the features.",
    "One row every 30 s of game clock. Nothing is said about the seconds between two rows; a lead change inside "
    "30 s is seen only at the next row.",
    "Extra periods: the time left is the time left in that period; a further extra period is not modelled.",
    "No team strength beyond the closing line, no player on the floor, no foul trouble of a player.",
    "Development walk-forward (4,766 games): rows with a probability of 0.7 to 0.9 saw the home side win 3 to 4 "
    "points less often than said, rows of 0.1 to 0.4 saw it win 2 to 3 points more often. The model is a little too "
    "sure in the middle of the range.",
    "A tie late in regulation with a strong favourite: the favourite's edge in a possible extra period is priced "
    "only when the extra period starts, so the probability steps there without an event (2 of 4,766 development games).",
    "The swing rule (PM-3) counts the step onto the last row. A calibrated probability must jump there when a close "
    "game ends without a score, a turnover or a foul in its last 30 s (3 of 5,298 development games; none of the "
    "2,650 held-out games of the read of 4 Dec 2026). So 0 swings is a bound on a rate per game, not a promise.",
)


def day_text(ordinal) -> str | None:
    return None if ordinal is None else dt.date.fromordinal(int(ordinal)).isoformat()


def model_card(model: M.Model, walk_forward: dict | None = None, development: dict | None = None,
               held_out: dict | None = None, held_out_log: dict | None = None, accepted: bool = False) -> dict:
    f = model.fitted_on
    return {
        "model_version": model.version, "family": model.family, "output": OUTPUT_METRIC_ID,
        "what": "P(home side wins) at a reading of the game clock, from the stored game state and the closing line",
        "status": "accepted" if accepted else "not accepted",
        "data": {"set": f.get("set"), "n_games": f.get("n_games"), "n_rows": f.get("n_rows"),
                 "source": "play-by-play of the licensed source, folded by src/msu_alpha/state; closing lines of the "
                           "held lines files", "split_rule": "E-SPLIT-1", "register_sha256": f.get("register_sha256")},
        "period": {"first_game_day": day_text(f.get("first_day")), "last_game_day": day_text(f.get("last_day"))},
        "grid_seconds": 30,
        "features": [{"name": n, "coefficient": float(b), "reads": FEATURE_SOURCES[n]}
                     for n, b in zip(model.spec.features, model.coef)],
        "spec": {"name": model.spec.name, "c": model.spec.c},
        "not_read": ["team identity", "player identity", "the source's own win probability", "end-of-game fields",
                     "ratings (the held ratings file is end of season)"],
        "fixed_numbers": {"sigma_margin_points": market.SIGMA_MARGIN, "sigma_source": market.SIGMA_SOURCE,
                          "ridge_per_row": M.RIDGE},
        "score_metric_ids": SCORE_METRIC_IDS,
        "walk_forward": walk_forward, "development": development, "held_out": held_out,
        "held_out_log": held_out_log,
        "band": "95 % interval of the parameter uncertainty, games as clusters",
        "known_failures": list(KNOWN_FAILURES),
    }


def models_dir(root=None) -> Path:
    return (Path(root) if root else paths.product_root()) / "wp" / "models"


def save(model: M.Model, card: dict, root=None) -> Path:
    """Model and card in one private file named by the model version. The file is rewritten when the card grows
    (the held-out scores are added to it); the model inside never changes under one version."""
    path = models_dir(root) / f"{model.version}.json"
    body = {"model": model.to_json(), "card": card}
    if root is None:
        paths.atomic_write(path, (json.dumps(body, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load(version: str, root=None) -> tuple:
    """(Model, card) of a stored version. LookupError when no card resolves (R-PR-16)."""
    path = models_dir(root) / f"{version}.json"
    if not path.exists():
        raise LookupError(f"no model card for version {version}")
    body = json.loads(path.read_text(encoding="utf-8"))
    return M.Model.from_json(body["model"]), body["card"]
