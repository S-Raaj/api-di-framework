# src/api_di_framework/services/auth.py
from __future__ import annotations

from typing import Optional

import requests

from api_di_framework.config import AuthConfig
from api_di_framework.core.http import request_with_retry
from api_di_framework.core.metrics import MetricsService
from api_di_framework.core.time import timed


class AuthService:
    def __init__(self, session: requests.Session, cfg: AuthConfig, metrics: MetricsService | None = None) -> None:
        self._session = session
        self._cfg = cfg
        self._metrics = metrics
        self._token: Optional[str] = None

    def token(self) -> str:
        if self._token:
            return self._token

        payload = {
            "grant_type": "client_credentials",
            "client_id": self._cfg.client_id,
            "client_secret": self._cfg.client_secret,
        }
        if self._cfg.scope:
            payload["scope"] = self._cfg.scope
        if self._cfg.audience:
            payload["audience"] = self._cfg.audience

        with timed(self._metrics, "auth_token_ms"):
            resp = request_with_retry(
                self._session,
                "POST",
                self._cfg.token_url,
                timeout_seconds=30,
                retries=3,
                backoff_seconds=2,
                data=payload,
            )

        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise ValueError("Token response missing 'access_token'")
        self._token = str(token)
        return self._token
