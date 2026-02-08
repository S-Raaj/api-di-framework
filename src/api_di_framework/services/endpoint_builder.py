# src/api_di_framework/services/endpoint_builder.py
from __future__ import annotations

from api_di_framework.config import ApiConfig, EndpointBuilderConfig
from api_di_framework.models import EndpointSet, TableSpec


class EndpointBuilderService:
    def build(self, table: TableSpec) -> EndpointSet: ...


class TemplateEndpointBuilder(EndpointBuilderService):
    def __init__(self, api: ApiConfig, cfg: EndpointBuilderConfig) -> None:
        self._api = api
        self._cfg = cfg

    def build(self, table: TableSpec) -> EndpointSet:
        data_path = self._cfg.data_template.format(table=table.name)
        data_url = self._api.base_url.rstrip("/") + "/" + data_path.lstrip("/")

        control_url = None
        if self._cfg.control_template:
            control_path = self._cfg.control_template.format(table=table.name)
            control_url = self._api.base_url.rstrip("/") + "/" + control_path.lstrip("/")

        return EndpointSet(table=table.name, data_url=data_url, control_url=control_url)
