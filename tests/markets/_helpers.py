"""Shared test helpers: a fixed clock, a config with chosen sources switched on, a recorded-fixture transport."""
import copy
import gzip
import json
from pathlib import Path

from msu_alpha.markets.config import MarketsConfig
from msu_alpha.markets.http import Response
from msu_alpha.markets.timeutil import parse_utc

FIX = Path(__file__).resolve().parent / "fixtures"
NOW = parse_utc("2026-12-04T05:00:00Z")          # 00:00 US-Eastern on 4 Dec 2026


def fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def config(tmp_path, monkeypatch, *enabled, **changes):
    """The repo config with the storage root in tmp_path and the named sources switched on."""
    monkeypatch.setenv("MSU_MARKETS_ROOT", str(tmp_path / "root"))
    data = copy.deepcopy(MarketsConfig.load().data)
    for name in enabled:
        data["sources"][name]["enabled"] = True
    for name, block in changes.items():
        data["sources"][name].update(block)
    for src in data["sources"].values():
        src["min_interval_s"] = 0
    return MarketsConfig(data)


class Clock:
    def __init__(self, start=NOW):
        self.t = start

    def __call__(self):
        return self.t


class Transport:
    """Answers from a list of (substring of the URL, body or Response or callable). Records every call."""

    def __init__(self, routes, headers=None):
        self.routes, self.headers, self.calls = routes, headers or {}, []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, dict(headers)))
        for part, answer in self.routes:
            if part in url:
                if callable(answer):
                    answer = answer(url, headers)
                if isinstance(answer, Response):
                    return answer
                return Response(200, dict(self.headers), json.dumps(answer).encode("utf-8"))
        return Response(404, {}, b"{}")

    def urls(self, part=""):
        return [u for _, u, _ in self.calls if part in u]


def stored_text(root):
    """Everything written under a folder, as one string (gzip bodies unpacked, Parquet as raw bytes)."""
    out = []
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            data = gzip.open(p, "rb").read() if p.suffix == ".gz" else p.read_bytes()
            out.append(data.decode("utf-8", "replace"))
    return "\n".join(out)
