# src/api_di_framework/services/validators.py
from __future__ import annotations

import os
import time
from typing import Any, Dict, Optional

from api_di_framework.config import ValidationConfig
from api_di_framework.models import DeliveredArtifacts, RunContext


class ValidationError(RuntimeError):
    pass


def _stable_for_seconds(path: str, stable_seconds: int) -> bool:
    last = os.path.getsize(path)
    start = time.time()
    while time.time() - start < stable_seconds:
        time.sleep(1)
        cur = os.path.getsize(path)
        if cur != last:
            return False
        last = cur
    return True


class FileTriggerValidatorService:
    def __init__(self, cfg: ValidationConfig) -> None:
        self._cfg = cfg

    def validate(
        self,
        ctx: RunContext,
        artifacts: DeliveredArtifacts,
        control_canonical: Optional[Dict[str, Any]] = None,
        stable_seconds: int = 30,
    ) -> None:
        if not self._cfg.enabled:
            return

        if not os.path.exists(artifacts.data_path):
            raise ValidationError(f"Data file not found: {artifacts.data_path}")

        if self._cfg.require_control_file:
            if not artifacts.control_path:
                raise ValidationError("Control/ack file required but not provided")
            if not os.path.exists(artifacts.control_path):
                raise ValidationError(f"Control/ack file not found: {artifacts.control_path}")

        # basic stability check (can be disabled/adjusted by completion policy too)
        if not _stable_for_seconds(artifacts.data_path, stable_seconds):
            raise ValidationError(f"Data file not stable (still changing): {artifacts.data_path}")

        if artifacts.control_path and not _stable_for_seconds(artifacts.control_path, stable_seconds):
            raise ValidationError(f"Control file not stable (still changing): {artifacts.control_path}")

        if self._cfg.require_business_date_match and control_canonical:
            ctrl_dt = control_canonical.get("business_date")
            if ctrl_dt:
                run_dt = ctx.business_date.isoformat()
                if str(ctrl_dt) != run_dt:
                    raise ValidationError(f"Business date mismatch: control={ctrl_dt}, run={run_dt}")
