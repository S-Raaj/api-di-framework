# src/api_di_framework/services/table_source.py
from __future__ import annotations

from typing import List

import requests

from api_di_framework.config import ApiConfig, TableSourceInfoApi, TableSourceStatic
from api_di_framework.core.http import request_with_retry
from api_di_framework.models import RunContext, TableSpec
from api_di_framework.services.auth import AuthService


class TableSource:
    def get_tables(self, ctx: RunContext) -> List[TableSpec]: ...


class StaticTableSource(TableSource):
    def __init__(self, cfg: TableSourceStatic) -> None:
        self._tables = cfg.tables

    def get_tables(self, ctx: RunContext) -> List[TableSpec]:
        return [TableSpec(name=t) for t in self._tables]


class InfoApiTableSource(TableSource):
    def __init__(self, session: requests.Session, api: ApiConfig, cfg: TableSourceInfoApi, auth: AuthService | None) -> None:
        self._session = session
        self._api = api
        self._cfg = cfg
        self._auth = auth

    def get_tables(self, ctx: RunContext) -> List[TableSpec]:
        url = self._api.base_url.rstrip("/") + "/" + self._cfg.endpoint.lstrip("/")
        headers = {}
        if self._auth:
            headers["Authorization"] = f"Bearer {self._auth.token()}"

        resp = request_with_retry(self._session, "GET", url, timeout_seconds=60, retries=3, backoff_seconds=2, headers=headers)
        body = resp.json()

        if isinstance(body, dict) and isinstance(body.get("tables"), list):
            items = body["tables"]
        elif isinstance(body, list):
            items = body
        else:
            raise ValueError("Unexpected info API response shape")

        out: List[TableSpec] = []
        for it in items:
            if isinstance(it, str):
                out.append(TableSpec(name=it))
            elif isinstance(it, dict):
                name = it.get("name") or it.get("table") or it.get("id")
                if not name:
                    raise ValueError("Info API table item missing name/table/id")
                out.append(TableSpec(name=str(name), meta=it))
            else:
                raise ValueError("Unsupported table item type from info API")
        return out
