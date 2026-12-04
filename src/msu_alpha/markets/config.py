"""Load config/markets.yaml and enforce the source gates (R-MK-08)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[3]
DEFAULT_PATH = REPO / "config" / "markets.yaml"


class SourceDisabled(RuntimeError):
    """Raised when code tries to use a source that is not enabled in config."""


@dataclass
class MarketsConfig:
    data: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path | None = None) -> "MarketsConfig":
        with open(path or DEFAULT_PATH, encoding="utf-8") as fh:
            return cls(yaml.safe_load(fh))

    def source(self, name: str) -> dict[str, Any]:
        try:
            return self.data["sources"][name]
        except KeyError:
            raise KeyError(f"unknown source {name!r}") from None

    def is_enabled(self, name: str) -> bool:
        return bool(self.source(name).get("enabled", False))

    def require_enabled(self, name: str) -> dict[str, Any]:
        """Return the source block, or raise SourceDisabled with the pending decision."""
        src = self.source(name)
        if not src.get("enabled", False):
            raise SourceDisabled(f"source {name!r} is disabled: {src.get('decision', 'no decision recorded')}")
        decision = str(src.get("decision", ""))
        if decision.startswith(("pending", "blocked")):
            raise SourceDisabled(f"source {name!r} is enabled but its decision is not recorded: {decision}")
        return src

    @classmethod
    def load_for_host(cls, path: str | Path | None = None) -> "MarketsConfig":
        """Repo config plus the host switch file `{storage_root}/host.yaml` (used by the command line only).

        The repo file ships every source disabled (R-MK-19). The collector host switches a source on in its
        private host file: `sources: {cbbd: {enabled: true}}`. Only `enabled` can be set there. The decision
        text is read from the repo file alone, so a source whose decision is pending or blocked stays refused
        by require_enabled() whatever the host file says.
        """
        cfg = cls.load(path)
        host = cfg.storage_root() / "host.yaml"
        if host.is_file():
            doc = yaml.safe_load(host.read_text(encoding="utf-8")) or {}
            for name, block in (doc.get("sources") or {}).items():
                if name in cfg.data["sources"] and isinstance(block, dict) and "enabled" in block:
                    cfg.data["sources"][name]["enabled"] = block["enabled"] is True
        return cfg

    def activity(self, name: str) -> tuple[bool, str]:
        """(may this source be called now, reason). Never raises; the HTTP client still enforces the gates."""
        src = self.source(name)
        decision = str(src.get("decision", ""))
        if decision.startswith(("pending", "blocked")) or not decision:
            return False, f"decision not recorded ({decision.split(':')[0] or 'none'})"
        if not src.get("enabled", False):
            return False, "disabled (not switched on in host.yaml)"
        if src.get("key_env") and not self.credential(name):
            return False, f"waiting for key {src['key_env']}"
        return True, "active"

    def credential(self, name: str) -> str | None:
        """Credentials come only from the environment (R-RG-07)."""
        env = self.source(name).get("key_env")
        return os.environ.get(env) if env else None

    def storage_root(self) -> Path:
        root = os.environ.get("MSU_MARKETS_ROOT") or self.data["storage"]["root"]
        return Path(root).expanduser()

    def results_dir(self) -> Path:
        return REPO / self.data["storage"]["results_dir"]

    def section(self, name: str) -> dict[str, Any]:
        return self.data[name]
