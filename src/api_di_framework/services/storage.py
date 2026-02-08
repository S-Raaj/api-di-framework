# src/api_di_framework/services/storage.py
from __future__ import annotations

import os
from typing import Optional

import requests

from api_di_framework.config import StorageConfig
from api_di_framework.core.http import request_with_retry
from api_di_framework.models import DownloadResult, DeliveredArtifacts, RunContext


class StorageWriter:
    def write_http_pull(self, ctx: RunContext, result: DownloadResult) -> str:
        raise NotImplementedError

    def write_file_trigger(self, ctx: RunContext, artifacts: DeliveredArtifacts) -> dict[str, str]:
        raise NotImplementedError


class LocalWriter(StorageWriter):
    def __init__(self, cfg: StorageConfig) -> None:
        self._cfg = cfg

    def write_http_pull(self, ctx: RunContext, result: DownloadResult) -> str:
        os.makedirs(self._cfg.output_dir, exist_ok=True)
        table_dir = os.path.join(self._cfg.output_dir, f"table={result.table}", f"business_date={ctx.business_date.isoformat()}", f"run_id={ctx.run_id}")
        os.makedirs(table_dir, exist_ok=True)

        if self._cfg.format == "jsonl":
            path = os.path.join(table_dir, "data.jsonl")
            if not result.rows:
                raise ValueError("jsonl format requires parsed JSON rows")
            import json
            with open(path, "w", encoding="utf-8") as f:
                for r in result.rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            return path

        if self._cfg.format == "csv":
            path = os.path.join(table_dir, "data.csv")
            if not result.raw_bytes:
                raise ValueError("csv format requires raw_bytes")
            with open(path, "wb") as f:
                f.write(result.raw_bytes)
            return path

        raise ValueError(f"Unsupported http_pull local format: {self._cfg.format}")

    def write_file_trigger(self, ctx: RunContext, artifacts: DeliveredArtifacts) -> dict[str, str]:
        os.makedirs(self._cfg.output_dir, exist_ok=True)
        table_dir = os.path.join(self._cfg.output_dir, f"table={artifacts.table}", f"business_date={ctx.business_date.isoformat()}", f"run_id={ctx.run_id}")
        os.makedirs(table_dir, exist_ok=True)

        out = {}
        data_out = os.path.join(table_dir, os.path.basename(artifacts.data_path))
        _copy_file(artifacts.data_path, data_out)
        out["data"] = data_out

        if artifacts.control_path:
            ctrl_out = os.path.join(table_dir, os.path.basename(artifacts.control_path))
            _copy_file(artifacts.control_path, ctrl_out)
            out["control"] = ctrl_out

        return out


def _copy_file(src: str, dst: str) -> None:
    with open(src, "rb") as r, open(dst, "wb") as w:
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            w.write(chunk)


class WebHdfsWriter(StorageWriter):
    """
    Minimal WebHDFS writer (insecure/user-based). Replace with your enterprise auth model as needed.
    """
    def __init__(self, session: requests.Session, cfg: StorageConfig) -> None:
        if not cfg.webhdfs_base_url:
            raise ValueError("storage.webhdfs_base_url is required for webhdfs mode")
        self._session = session
        self._cfg = cfg

    def _hdfs_path_prefix(self, ctx: RunContext, table: str) -> str:
        return f"{self._cfg.output_dir.rstrip('/')}/table={table}/business_date={ctx.business_date.isoformat()}/run_id={ctx.run_id}"

    def write_http_pull(self, ctx: RunContext, result: DownloadResult) -> str:
        prefix = self._hdfs_path_prefix(ctx, result.table)

        if self._cfg.format == "jsonl":
            if not result.rows:
                raise ValueError("jsonl requires rows")
            import json
            payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in result.rows).encode("utf-8")
            return self._create_file(f"{prefix}/data.jsonl", payload)

        if self._cfg.format == "csv":
            if not result.raw_bytes:
                raise ValueError("csv requires raw_bytes")
            return self._create_file(f"{prefix}/data.csv", result.raw_bytes)

        raise ValueError(f"Unsupported http_pull webhdfs format: {self._cfg.format}")

    def write_file_trigger(self, ctx: RunContext, artifacts: DeliveredArtifacts) -> dict[str, str]:
        prefix = self._hdfs_path_prefix(ctx, artifacts.table)
        out = {}
        out["data"] = self._create_file_from_local(f"{prefix}/{os.path.basename(artifacts.data_path)}", artifacts.data_path)
        if artifacts.control_path:
            out["control"] = self._create_file_from_local(f"{prefix}/{os.path.basename(artifacts.control_path)}", artifacts.control_path)
        return out

    def _create_file_from_local(self, hdfs_path: str, local_path: str) -> str:
        with open(local_path, "rb") as f:
            data = f.read()
        return self._create_file(hdfs_path, data)

    def _create_file(self, hdfs_path: str, data: bytes) -> str:
        # WebHDFS create: PUT ...?op=CREATE then PUT to redirect URL
        base = self._cfg.webhdfs_base_url.rstrip("/")
        user = self._cfg.webhdfs_user or "<HDFS_USER_PLACEHOLDER>"

        init_url = f"{base}{hdfs_path}?op=CREATE&overwrite=true&user.name={user}"
        resp = request_with_retry(self._session, "PUT", init_url, timeout_seconds=60, retries=3, backoff_seconds=2, allow_redirects=False)
        if resp.status_code not in (201, 307):
            raise RuntimeError(f"WebHDFS CREATE failed: status={resp.status_code}, body={resp.text}")

        if resp.status_code == 201:
            return hdfs_path  # some deployments create immediately (rare)

        redirect = resp.headers.get("Location")
        if not redirect:
            raise RuntimeError("WebHDFS CREATE missing redirect Location header")

        put = request_with_retry(self._session, "PUT", redirect, timeout_seconds=300, retries=3, backoff_seconds=2, data=data)
        if put.status_code not in (200, 201):
            raise RuntimeError(f"WebHDFS upload failed: status={put.status_code}, body={put.text}")
        return hdfs_path