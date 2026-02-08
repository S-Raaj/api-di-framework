# src/api_di_framework/services/paging.py
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

import requests

from api_di_framework.config import PagingConfig
from api_di_framework.core.http import request_with_retry


def _extract_next_link(obj: Any, field: str) -> Optional[str]:
    # Supports simple "next" field or dotted "links.next"
    cur = obj
    for part in field.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return str(cur) if cur else None


class PagingStrategy:
    def fetch_all(
        self,
        session: requests.Session,
        url: str,
        headers: Dict[str, str],
        base_params: Dict[str, Any],
        timeout_seconds: int,
        retries: int,
        backoff_seconds: int,
    ) -> Iterable[Dict[str, Any]]:
        raise NotImplementedError


class NoPaging(PagingStrategy):
    def fetch_all(self, session, url, headers, base_params, timeout_seconds, retries, backoff_seconds):
        resp = request_with_retry(session, "GET", url, timeout_seconds, retries, backoff_seconds, headers=headers, params=base_params or None)
        body = resp.json()
        if isinstance(body, list):
            yield from body
        elif isinstance(body, dict) and isinstance(body.get("data"), list):
            yield from body["data"]
        else:
            raise ValueError("Unexpected JSON shape for no-paging mode")


class PagePaging(PagingStrategy):
    def __init__(self, cfg: PagingConfig) -> None:
        self._cfg = cfg

    def fetch_all(self, session, url, headers, base_params, timeout_seconds, retries, backoff_seconds):
        page = self._cfg.start_page
        seen_pages = 0
        while True:
            if self._cfg.max_pages is not None and seen_pages >= self._cfg.max_pages:
                break

            params = dict(base_params or {})
            params[self._cfg.page_param] = page
            params[self._cfg.size_param] = self._cfg.page_size

            resp = request_with_retry(session, "GET", url, timeout_seconds, retries, backoff_seconds, headers=headers, params=params)
            body = resp.json()
            if isinstance(body, list):
                rows = body
            else:
                rows = body.get("data") if isinstance(body, dict) else None

            if not rows:
                break

            for r in rows:
                yield r

            page += 1
            seen_pages += 1


class CursorPaging(PagingStrategy):
    def __init__(self, cfg: PagingConfig) -> None:
        self._cfg = cfg

    def fetch_all(self, session, url, headers, base_params, timeout_seconds, retries, backoff_seconds):
        cursor = self._cfg.initial_cursor
        while True:
            params = dict(base_params or {})
            params[self._cfg.size_param] = self._cfg.page_size
            if cursor:
                params[self._cfg.cursor_param] = cursor

            resp = request_with_retry(session, "GET", url, timeout_seconds, retries, backoff_seconds, headers=headers, params=params)
            body = resp.json()

            rows = body if isinstance(body, list) else (body.get("data") if isinstance(body, dict) else None)
            if rows:
                for r in rows:
                    yield r

            next_cursor = None
            if isinstance(body, dict) and self._cfg.cursor_field in body:
                next_cursor = body.get(self._cfg.cursor_field)

            if not next_cursor:
                break
            cursor = str(next_cursor)


class NextLinkPaging(PagingStrategy):
    def __init__(self, cfg: PagingConfig) -> None:
        self._cfg = cfg

    def fetch_all(self, session, url, headers, base_params, timeout_seconds, retries, backoff_seconds):
        next_url: Optional[str] = url
        first = True
        while next_url:
            params = dict(base_params or {}) if first else None
            first = False

            resp = request_with_retry(session, "GET", next_url, timeout_seconds, retries, backoff_seconds, headers=headers, params=params)
            body = resp.json()

            rows = body if isinstance(body, list) else (body.get("data") if isinstance(body, dict) else None)
            if rows:
                for r in rows:
                    yield r

            next_url = _extract_next_link(body, self._cfg.next_link_field) if isinstance(body, dict) else None


def build_paging_strategy(cfg: PagingConfig) -> PagingStrategy:
    if cfg.mode == "none":
        return NoPaging()
    if cfg.mode == "page":
        return PagePaging(cfg)
    if cfg.mode == "cursor":
        return CursorPaging(cfg)
    if cfg.mode == "nextLink":
        return NextLinkPaging(cfg)
    raise ValueError(f"Unsupported paging mode: {cfg.mode}")
