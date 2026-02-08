from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import date, datetime
from typing import Any, Dict

from api_di_framework.config import AppConfig
from api_di_framework.core.logging import StructuredLogger
from api_di_framework.core.metrics import InMemoryMetrics
from api_di_framework.models import RunContext
from api_di_framework.orchestration.orchestrator import Orchestrator
from api_di_framework.services.storage import LocalWriter, WebHdfsWriter

import requests


def _load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()

    if path.endswith((".yaml", ".yml")):
        try:
            import yaml  # optional dependency
        except ImportError as exc:
            raise RuntimeError("YAML config requires optional dependency: pip install -e '.[yaml]'") from exc
        return yaml.safe_load(raw)

    return json.loads(raw)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--business-date", required=False, help="YYYY-MM-DD")
    p.add_argument("--run-id", required=False)
    p.add_argument("--metrics-out", required=False, help="Optional path to write metrics JSON")
    p.add_argument("--log-dir", required=False, default="logs", help="Directory for per-run logs")
    p.add_argument("--no-console-log", action="store_true", help="Disable console logging")
    args = p.parse_args()

    cfg_dict = _load_config(args.config)
    cfg = AppConfig.model_validate(cfg_dict)

    biz = date.fromisoformat(args.business_date) if args.business_date else date.today()
    run_id = args.run_id or str(uuid.uuid4())
    ctx = RunContext(business_date=biz, run_id=run_id, domain=cfg.domain)

    os.makedirs(args.log_dir, exist_ok=True)
    info_log_path = os.path.join(args.log_dir, f"run_{ctx.run_id}.info.log")
    error_log_path = os.path.join(args.log_dir, f"run_{ctx.run_id}.error.log")

    logger = StructuredLogger(
        info_log_path=info_log_path,
        error_log_path=error_log_path,
        also_console=not args.no_console_log,
    )
    metrics = InMemoryMetrics()

    logger.info(
        "cli_start",
        cwd=os.getcwd(),
        config_path=os.path.abspath(args.config),
        storage_mode=cfg.storage.mode,
        storage_output_dir=os.path.abspath(cfg.storage.output_dir),
        business_date=ctx.business_date.isoformat(),
        run_id=ctx.run_id,
        info_log_path=os.path.abspath(info_log_path),
        error_log_path=os.path.abspath(error_log_path),
    )

    orch = Orchestrator(cfg, logger, metrics)

    if cfg.storage.mode == "local":
        writer = LocalWriter(cfg.storage)
    else:
        writer = WebHdfsWriter(requests.Session(), cfg.storage)

    try:
        result = orch.run(ctx, writer)
        metrics_payload = {"counters": metrics.counters, "timings": metrics.timings}
        logger.info("metrics_summary", metrics=metrics_payload)

        if args.metrics_out:
            os.makedirs(os.path.dirname(args.metrics_out) or ".", exist_ok=True)
            with open(args.metrics_out, "w", encoding="utf-8") as f:
                json.dump(metrics_payload, f, indent=2)

        print(json.dumps(result, indent=2))

    except Exception as exc:
        # Ensure failures are captured in error log with run_id and business_date
        logger.error("pipeline_failed", run_id=ctx.run_id, business_date=ctx.business_date.isoformat(), error=str(exc))
        raise


if __name__ == "__main__":
    main()