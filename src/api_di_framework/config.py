# src/api_di_framework/config.py
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class AuthConfig(BaseModel):
    token_url: str
    client_id: str
    client_secret: str
    scope: Optional[str] = None
    audience: Optional[str] = None


class ApiConfig(BaseModel):
    base_url: str


class TableSourceStatic(BaseModel):
    type: Literal["static"] = "static"
    tables: List[str]


class TableSourceInfoApi(BaseModel):
    type: Literal["info_api"] = "info_api"
    endpoint: str  # relative path like /v1/datasets


TableSourceConfig = TableSourceStatic | TableSourceInfoApi


class EndpointBuilderConfig(BaseModel):
    data_template: str
    control_template: Optional[str] = None


class DateInjectionConfig(BaseModel):
    mode: Literal["query", "header", "path"] = "query"
    name: str = "businessDate"
    format: str = "%Y-%m-%d"  # strftime format


class PagingConfig(BaseModel):
    mode: Literal["none", "page", "cursor", "nextLink"] = "none"
    page_size: int = 10000

    # page mode
    page_param: str = "page"
    size_param: str = "pageSize"
    start_page: int = 1
    max_pages: Optional[int] = None

    # cursor mode
    cursor_param: str = "cursor"
    cursor_field: str = "nextCursor"
    initial_cursor: Optional[str] = None

    # nextLink mode
    next_link_field: str = "next"


class HttpPullAcquisitionConfig(BaseModel):
    mode: Literal["http_pull"] = "http_pull"
    accept: Literal["application/json", "text/csv"] = "application/json"
    timeout_seconds: int = 60
    retries: int = 3
    backoff_seconds: int = 2
    paging: PagingConfig = Field(default_factory=PagingConfig)


class FileTriggerApiConfig(BaseModel):
    url: str                      # absolute or relative (if relative, base_url applied)
    method: Literal["POST"] = "POST"
    headers: Dict[str, str] = Field(default_factory=dict)
    body_template: Dict[str, Any] = Field(default_factory=dict)


class DeliveryCheckConfig(BaseModel):
    mode: Literal["ack_file", "api_status", "hybrid"] = "hybrid"
    timeout_seconds: int = 1800
    poll_interval_seconds: int = 20
    stable_seconds: int = 30

    # filesystem-based completion
    edge_path: Optional[str] = None
    data_glob: str = "{table}_{business_date}*.gz"
    control_glob: str = "{table}_{business_date}*.ack"


class ControlKvParserConfig(BaseModel):
    delimiter: str = "="
    lowercase_keys: bool = True
    trim: bool = True
    comment_prefixes: List[str] = Field(default_factory=lambda: ["#", ";"])


class ControlMappingConfig(BaseModel):
    # canonical_field -> list of possible raw keys
    fields: Dict[str, List[str]] = Field(default_factory=dict)


class ControlTransformDate(BaseModel):
    type: Literal["date"] = "date"
    input_format: str = "%Y%m%d"
    output_format: str = "%Y-%m-%d"


class ControlTransformsConfig(BaseModel):
    business_date: Optional[ControlTransformDate] = None


class ControlConfig(BaseModel):
    parser: ControlKvParserConfig = Field(default_factory=ControlKvParserConfig)
    mapping: ControlMappingConfig = Field(default_factory=ControlMappingConfig)
    transforms: ControlTransformsConfig = Field(default_factory=ControlTransformsConfig)


class FileTriggerAcquisitionConfig(BaseModel):
    mode: Literal["file_trigger"] = "file_trigger"
    trigger_api: FileTriggerApiConfig
    delivery_check: DeliveryCheckConfig = Field(default_factory=DeliveryCheckConfig)
    control: ControlConfig = Field(default_factory=ControlConfig)
    timeout_seconds: int = 60
    retries: int = 3
    backoff_seconds: int = 2


AcquisitionConfig = HttpPullAcquisitionConfig | FileTriggerAcquisitionConfig


class ValidationConfig(BaseModel):
    enabled: bool = True
    require_control_file: bool = True
    require_business_date_match: bool = True
    # Add more generic validators toggles as needed


class StorageConfig(BaseModel):
    mode: Literal["local", "webhdfs"] = "local"
    output_dir: str
    # http_pull supports jsonl/csv, file_trigger typically stores gzip + ack
    format: Literal["jsonl", "csv", "gzip"] = "jsonl"

    # WebHDFS options
    webhdfs_base_url: Optional[str] = None   # e.g., https://<nn-host>:<port>/webhdfs/v1
    webhdfs_user: Optional[str] = None       # use placeholder; real auth may differ


class AppConfig(BaseModel):
    domain: Optional[str] = None
    auth: Optional[AuthConfig] = None
    api: ApiConfig
    table_source: TableSourceConfig
    endpoint_builder: EndpointBuilderConfig
    request_date: DateInjectionConfig = Field(default_factory=DateInjectionConfig)
    acquisition: AcquisitionConfig
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    storage: StorageConfig