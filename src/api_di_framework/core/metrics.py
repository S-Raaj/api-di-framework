# src/api_di_framework/core/metrics.py
from __future__ import annotations

from typing import Any, Dict, List


class MetricsService:
    def inc(self, name: str, value: int = 1, **tags: Any) -> None: ...
    def observe_ms(self, name: str, duration_ms: int, **tags: Any) -> None: ...


class InMemoryMetrics(MetricsService):
    def __init__(self) -> None:
        self.counters: Dict[str, int] = {}
        self.timings: Dict[str, List[int]] = {}

    def inc(self, name: str, value: int = 1, **tags: Any) -> None:
        key = self._key(name, tags)
        self.counters[key] = self.counters.get(key, 0) + value

    def observe_ms(self, name: str, duration_ms: int, **tags: Any) -> None:
        key = self._key(name, tags)
        self.timings.setdefault(key, []).append(duration_ms)

    @staticmethod
    def _key(name: str, tags: Dict[str, Any]) -> str:
        if not tags:
            return name
        tag_str = ",".join(f"{k}={tags[k]}" for k in sorted(tags))
        return f"{name}|{tag_str}"
