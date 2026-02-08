# src/api_di_framework/services/acquisition/file_trigger.py
from __future__ import annotations

import os
from typing import Any, Dict, Optional

import requests

from api_di_framework.config import DateInjectionConfig, FileTriggerAcquisitionConfig
from api_di_framework.core.http import request_with_retry
from api_di_framework.core.metrics import MetricsService
from api_di_framework.core.time import timed
from api_di_framework.models import DeliveredArtifacts, EndpointSet, RunContext
from api_di_framework.services.acquisition.completion import AckFileCompletionPolicy, CompletionResult
from api_di_framework.services.auth import AuthService
from api_di_framework.services.control_kv import parse_and_normalize_control


def _apply_templates(obj: Dict[str, Any], table: str, business_date_iso: str) -> Dict[str, Any]:
    yyyymmdd = business_date_iso.replace("-", "")
    def render(v: Any) -> Any:
        if isinstance(v, str):
            return v.format(table=table, business_date=yyyymmdd, business_date_iso=business_date_iso)
        if isinstance(v, dict):
            return {k: render(vv) for k, vv in v.items()}
        if isinstance(v, list):
            return [render(x) for x in v]
        return v
    return render(obj)


class FileTriggerAcquisition:
    def __init__(
        self,
        session: requests.Session,
        cfg: FileTriggerAcquisitionConfig,
        date_cfg: DateInjectionConfig,
        auth: AuthService | None,
        metrics: MetricsService | None = None,
        status_url_template: Optional[str] = None,  # optional future extension
    ) -> None:
        self._session = session
        self._cfg = cfg
        self._date_cfg = date_cfg
        self._auth = auth
        self._metrics = metrics
        self._ack_completion = AckFileCompletionPolicy(cfg.delivery_check)

        self._status_url_template = status_url_template

    def acquire(self, ctx: RunContext, endpoints: EndpointSet) -> DeliveredArtifacts:
        # 1) Trigger transfer
        headers = dict(self._cfg.trigger_api.headers)
        if self._auth:
            headers["Authorization"] = f"Bearer {self._auth.token()}"

        body = _apply_templates(self._cfg.trigger_api.body_template, endpoints.table, ctx.business_date.isoformat())

        trigger_url = self._cfg.trigger_api.url
        if trigger_url.startswith("/"):
            # relative to base_url is expected to be already applied by domain config; keep strict here if you prefer
            raise ValueError("file_trigger.trigger_api.url must be absolute in this skeleton")

        with timed(self._metrics, "file_trigger_request_ms", table=endpoints.table):
            resp = request_with_retry(
                self._session,
                self._cfg.trigger_api.method,
                trigger_url,
                timeout_seconds=self._cfg.timeout_seconds,
                retries=self._cfg.retries,
                backoff_seconds=self._cfg.backoff_seconds,
                headers=headers,
                json=body,
            )

        # Many providers return 202 + request_id
        transfer_request_id = None
        try:
            j = resp.json()
            transfer_request_id = j.get("request_id") or j.get("id") or j.get("transferRequestId")
        except Exception:
            pass

        # 2) Wait for completion (here we implement ack-file completion; api-status can be added cleanly)
        completion: CompletionResult = self._ack_completion.wait(ctx, endpoints.table, str(transfer_request_id) if transfer_request_id else None)

        # 3) Parse control/ack if present
        raw_kv = None
        canonical = None
        if completion.control_path and os.path.exists(completion.control_path):
            with open(completion.control_path, "r", encoding="utf-8", errors="replace") as f:
                parsed = parse_and_normalize_control(f.read(), self._cfg.control)
            raw_kv = parsed.raw_kv
            canonical = parsed.canonical

        return DeliveredArtifacts(
            table=endpoints.table,
            business_date_iso=ctx.business_date.isoformat(),
            data_path=completion.data_path,
            control_path=completion.control_path,
            transfer_request_id=completion.transfer_request_id,
            raw_control_kv=raw_kv,
            control_meta=canonical,
        )