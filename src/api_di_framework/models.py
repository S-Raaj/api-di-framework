# src/api_di_framework/models.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class RunContext:
    business_date: date
    run_id: str
    domain: Optional[str] = None


@dataclass(frozen=True)
class TableSpec:
    name: str
    meta: Dict[str, Any] | None = None


@dataclass(frozen=True)
class EndpointSet:
    table: str
    data_url: str
    control_url: Optional[str] = None


@dataclass(frozen=True)
class DownloadResult:
    table: str
    content_type: str
    rows: Optional[list[dict[str, Any]]] = None
    raw_bytes: Optional[bytes] = None
    meta: Dict[str, Any] | None = None


@dataclass(frozen=True)
class DeliveredArtifacts:
    table: str
    business_date_iso: str
    data_path: str
    control_path: Optional[str]
    transfer_request_id: Optional[str] = None
    raw_control_kv: Optional[Dict[str, str]] = None
    control_meta: Optional[Dict[str, Any]] = None