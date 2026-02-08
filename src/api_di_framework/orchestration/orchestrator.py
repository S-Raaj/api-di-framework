# src/api_di_framework/orchestration/orchestrator.py
from __future__ import annotations

from typing import Any, Dict, Optional

import requests

from api_di_framework.config import AppConfig
from api_di_framework.core.logging import LoggerService
from api_di_framework.core.metrics import MetricsService
from api_di_framework.models import RunContext
from api_di_framework.services.auth import AuthService
from api_di_framework.services.endpoint_builder import TemplateEndpointBuilder
from api_di_framework.services.table_source import InfoApiTableSource, StaticTableSource
from api_di_framework.services.validators import FileTriggerValidatorService


class Orchestrator:
    def __init__(self, cfg: AppConfig, logger: LoggerService, metrics: Optional[MetricsService] = None) -> None:
        self._cfg = cfg
        self._logger = logger
        self._metrics = metrics
        self._session = requests.Session()

        self._auth = AuthService(self._session, cfg.auth, metrics) if cfg.auth else None

        if cfg.table_source.type == "static":
            self._table_source = StaticTableSource(cfg.table_source)
        else:
            self._table_source = InfoApiTableSource(self._session, cfg.api, cfg.table_source, self._auth)

        self._endpoint_builder = TemplateEndpointBuilder(cfg.api, cfg.endpoint_builder)

        # Storage is wired in cli.py (so domain teams can swap easily)

    def run(self, ctx: RunContext, storage_writer) -> Dict[str, Any]:
        self._logger.info("pipeline_start", run_id=ctx.run_id, business_date=ctx.business_date.isoformat(), domain=self._cfg.domain)
        tables = self._table_source.get_tables(ctx)
        if self._metrics:
            self._metrics.inc("tables_discovered", len(tables), domain=self._cfg.domain or "unknown")

        outputs: Dict[str, Any] = {}

        for t in tables:
            endpoints = self._endpoint_builder.build(t)
            self._logger.info("table_start", table=t.name, run_id=ctx.run_id, business_date=ctx.business_date.isoformat())

            if self._cfg.acquisition.mode == "http_pull":
                from api_di_framework.services.acquisition.http_pull import HttpPullAcquisition
                acq = HttpPullAcquisition(self._session, self._cfg.acquisition, self._cfg.request_date, self._auth, self._metrics)
                result = acq.acquire(ctx, endpoints)
                out_path = storage_writer.write_http_pull(ctx, result)
                outputs[t.name] = {"data": out_path}
                self._logger.info("table_success", table=t.name, output=out_path)

            elif self._cfg.acquisition.mode == "file_trigger":
                from api_di_framework.services.acquisition.file_trigger import FileTriggerAcquisition
                acq = FileTriggerAcquisition(self._session, self._cfg.acquisition, self._cfg.request_date, self._auth, self._metrics)
                artifacts = acq.acquire(ctx, endpoints)

                # Validate (generic)
                v = FileTriggerValidatorService(self._cfg.validation)
                v.validate(ctx, artifacts, control_canonical=artifacts.control_meta, stable_seconds=self._cfg.acquisition.delivery_check.stable_seconds)

                out = storage_writer.write_file_trigger(ctx, artifacts)
                outputs[t.name] = out
                self._logger.info("table_success", table=t.name, outputs=out)

            else:
                raise ValueError(f"Unsupported acquisition mode: {self._cfg.acquisition.mode}")

        self._logger.info("pipeline_success", run_id=ctx.run_id)
        return {"outputs": outputs}
