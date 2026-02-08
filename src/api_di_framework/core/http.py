# src/api_di_framework/core/http.py
from __future__ import annotations

import time
from typing import Any, Optional

import requests


def request_with_retry(
    session: requests.Session,
    method: str,
    url: str,
    timeout_seconds: int,
    retries: int,
    backoff_seconds: int,
    **kwargs: Any,
) -> requests.Response:
    last_exc: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.request(method, url, timeout=timeout_seconds, **kwargs)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(backoff_seconds * attempt)
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(backoff_seconds * attempt)
                continue
            raise
    raise RuntimeError("Unreachable") from last_exc
