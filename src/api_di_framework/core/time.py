# src/api_di_framework/core/time.py
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator, Optional

from .metrics import MetricsService


@contextmanager
def timed(metrics: Optional[MetricsService], name: str, **tags):
    start = time.time()
    try:
        yield
    finally:
        if metrics:
            metrics.observe_ms(name, int((time.time() - start) * 1000), **tags)
