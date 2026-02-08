# src/api_di_framework/services/acquisition/http_pull.py
from __future__ import annotations

from typing import Any, Dict

import requests

from api_di_framework.config import DateInjectionConfig, HttpPullAcquisitionConfig
from api_di_framework.core.http import request_with_retry
from api_di_framework.core.time import timed
from api_di_framework.models import DownloadResult, EndpointSet, RunContext
from api_di_framework.services.auth import AuthService
from api_di_framework.services.paging import build_paging_strategy
from api_di_framework.core.metrics import MetricsService


def _inject_business_date(cfg: DateInjectionConfig, ctx: RunContext, params: Dict[str, Any], headers: Dict[str, str], url: str) -> tuple[str, Dict[str, Any], Dict[str, str]]:
    val = ctx.business_date.strftime(cfg.format)
    if cfg.mode == "query":
        params[cfg.name] = val
    elif cfg.mode == "header":
        headers[cfg.name] = val
    elif cfg.mode == "path":
        url = url.format(**{cfg.name: val, "business_date": val})
    else:
        raise ValueError(f"Unsupported date injection mode: {cfg.mode}")
    return url, params, headers


class HttpPullAcquisition:
    def __init__(
        self,
        session: requests.Session,
        cfg: HttpPullAcquisitionConfig,
        date_cfg: DateInjectionConfig,
        auth: AuthService | None,
        metrics: MetricsService | None = None,
    ) -> None:
        self._session = session
        self._cfg = cfg
        self._date_cfg = date_cfg
        self._auth = auth
        self._metrics = metrics
        self._paging = build_paging_strategy(cfg.paging)

    def acquire(self, ctx: RunContext, endpoints: EndpointSet) -> DownloadResult:
        headers = {"Accept": self._cfg.accept}
        if self._auth:
            headers["Authorization"] = f"Bearer {self._auth.token()}"
        params: Dict[str, Any] = {}

        url, params, headers = _inject_business_date(self._date_cfg, ctx, params, headers, endpoints.data_url)

        if self._cfg.accept == "text/csv":
            with timed(self._metrics, "http_pull_download_ms", table=endpoints.table):
                resp = request_with_retry(
                    self._session, "GET", url,
                    timeout_seconds=self._cfg.timeout_seconds,
                    retries=self._cfg.retries,
                    backoff_seconds=self._cfg.backoff_seconds,
                    headers=headers,
                    params=params or None,
                )
            return DownloadResult(table=endpoints.table, content_type=resp.headers.get("Content-Type", "text/csv"), raw_bytes=resp.content, meta={"url": url})

        # JSON + paging
        rows = []
        with timed(self._metrics, "http_pull_download_ms", table=endpoints.table):
            for r in self._paging.fetch_all(
                self._session, url, headers, params,
                timeout_seconds=self._cfg.timeout_seconds,
                retries=self._cfg.retries,
                backoff_seconds=self._cfg.backoff_seconds,
            ):
                rows.append(r)
        if self._metrics:
            self._metrics.inc("rows_downloaded", len(rows), table=endpoints.table)
        return DownloadResult(table=endpoints.table, content_type="application/json", rows=rows, meta={"url": url, "paging_mode": self._cfg.paging.mode})
