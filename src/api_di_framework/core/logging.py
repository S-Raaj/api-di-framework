# src/api_di_framework/core/logging.py
from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional


class LoggerService:
    def info(self, event: str, **fields: Any) -> None: ...
    def error(self, event: str, **fields: Any) -> None: ...


class StructuredLogger(LoggerService):
    def __init__(self, name: str = "api_di_framework",
                 level: int = logging.INFO,
                 info_log_path:Optional[str] = None,
                 error_log_path:Optional[str] = None,
    also_console:bool = True,
    max_bytes: int = 50 * 1024 * 1024,
    backup_count: int = 5,
    ) -> None:
        self._logger = logging.getLogger(name)
        self._logger.setLevel(level)
        self._logger.properties = False

        formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        if self._logger.handlers:
            return

        if also_console:
            ch = logging.StreamHandler()
            ch.setFormatter(formatter)
            ch.setLevel(level)
            self._logger.addHandler(ch)
        if info_log_path:
            ih = RotatingFileHandler(info_log_path, maxBytes=max_bytes, backupCount=backup_count)
            ih.setFormatter(formatter)
            ih.setLevel(logging.INFO)
            self._logger.addHandler(ih)

        if error_log_path:
            eh = RotatingFileHandler(error_log_path, maxBytes=max_bytes, backupCount=backup_count)
            eh.setFormatter(formatter)
            eh.setLevel(logging.ERROR)
            self._logger.addHandler(eh)


    def info(self, event: str, **fields: Any) -> None:
        self._logger.info(self._format(event, fields))

    def error(self, event: str, **fields: Any) -> None:
        self._logger.error(self._format(event, fields))

    @staticmethod
    def _format(event: str, fields: Dict[str, Any]) -> str:
        payload = {"event": event, **fields}
        return json.dumps(payload, default=str)
