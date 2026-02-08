# src/api_di_framework/services/acquisition/completion.py
from __future__ import annotations

import glob
import os
import time
from dataclasses import dataclass
from typing import Optional

import requests

from api_di_framework.config import DeliveryCheckConfig
from api_di_framework.core.http import request_with_retry
from api_di_framework.models import RunContext


@dataclass(frozen=True)
class CompletionResult:
    data_path: str
    control_path: Optional[str]
    transfer_request_id: Optional[str] = None


def _render(pattern: str, table: str, business_date: str) -> str:
    # business_date provided as YYYY-MM-DD; often filenames prefer YYYYMMDD
    yyyymmdd = business_date.replace("-", "")
    return pattern.format(table=table, business_date=yyyymmdd, business_date_iso=business_date)


def _pick_latest(paths: list[str]) -> Optional[str]:
    if not paths:
        return None
    return max(paths, key=lambda p: os.path.getmtime(p))


class AckFileCompletionPolicy:
    def __init__(self, cfg: DeliveryCheckConfig) -> None:
        if not cfg.edge_path:
            raise ValueError("delivery_check.edge_path is required for ack_file completion")
        self._cfg = cfg

    def wait(self, ctx: RunContext, table: str, transfer_request_id: Optional[str] = None) -> CompletionResult:
        deadline = time.time() + self._cfg.timeout_seconds
        edge = self._cfg.edge_path.rstrip("/")

        data_glob = os.path.join(edge, _render(self._cfg.data_glob, table, ctx.business_date.isoformat()))
        ctrl_glob = os.path.join(edge, _render(self._cfg.control_glob, table, ctx.business_date.isoformat()))

        while time.time() < deadline:
            data_candidates = glob.glob(data_glob)
            ctrl_candidates = glob.glob(ctrl_glob)

            data_path = _pick_latest(data_candidates)
            ctrl_path = _pick_latest(ctrl_candidates) if ctrl_candidates else None

            if data_path and (ctrl_path or self._cfg.mode != "ack_file"):
                return CompletionResult(data_path=data_path, control_path=ctrl_path, transfer_request_id=transfer_request_id)

            time.sleep(self._cfg.poll_interval_seconds)

        raise TimeoutError(f"Timed out waiting for delivery: table={table}, data_glob={data_glob}, control_glob={ctrl_glob}")


class ApiStatusCompletionPolicy:
    """
    Placeholder: implement if your provider gives a status endpoint.
    For now, this class demonstrates where it fits.
    """
    def __init__(self, session: requests.Session, cfg: DeliveryCheckConfig, status_url_template: str) -> None:
        self._session = session
        self._cfg = cfg
        self._tpl = status_url_template

    def wait(self, ctx: RunContext, table: str, transfer_request_id: Optional[str]) -> CompletionResult:
        if not transfer_request_id:
            raise ValueError("transfer_request_id required for api_status completion")
        deadline = time.time() + self._cfg.timeout_seconds

        while time.time() < deadline:
            url = self._tpl.format(request_id=transfer_request_id, table=table)
            resp = request_with_retry(self._session, "GET", url, timeout_seconds=30, retries=3, backoff_seconds=2)
            body = resp.json()

            status = str(body.get("status", "")).upper()
            if status == "COMPLETED":
                # If API returns filenames/paths, populate them here. Otherwise use ack-file locator or config.
                data_path = body.get("data_path")
                control_path = body.get("control_path")
                if not data_path:
                    raise ValueError("Status API completed but did not provide data_path")
                return CompletionResult(data_path=str(data_path), control_path=str(control_path) if control_path else None, transfer_request_id=transfer_request_id)

            if status in ("FAILED", "ERROR"):
                raise RuntimeError(f"Transfer failed for request_id={transfer_request_id}: {body}")

            time.sleep(self._cfg.poll_interval_seconds)

        raise TimeoutError(f"Timed out waiting for status: request_id={transfer_request_id}")