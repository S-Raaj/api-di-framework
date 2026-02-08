# src/api_di_framework/services/control_kv.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from api_di_framework.config import ControlConfig


@dataclass(frozen=True)
class ParsedControl:
    raw_kv: Dict[str, str]
    canonical: Dict[str, Any]


class KeyValueParser:
    def parse(self, text: str) -> Dict[str, str]:
        raise NotImplementedError


class SimpleKeyValueParser(KeyValueParser):
    def __init__(self, delimiter: str = "=", lowercase_keys: bool = True, trim: bool = True, comment_prefixes: Optional[List[str]] = None):
        self._delimiter = delimiter
        self._lower = lowercase_keys
        self._trim = trim
        self._comments = comment_prefixes or ["#", ";"]

    def parse(self, text: str) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for line in text.splitlines():
            s = line.strip() if self._trim else line
            if not s:
                continue
            if any(s.startswith(p) for p in self._comments):
                continue
            if self._delimiter not in s:
                continue
            k, v = s.split(self._delimiter, 1)
            k = k.strip() if self._trim else k
            v = v.strip() if self._trim else v
            if self._lower:
                k = k.lower()
            out[k] = v
        return out


def _pick_first(raw: Dict[str, str], candidates: List[str]) -> Optional[str]:
    for c in candidates:
        key = c.lower()
        if key in raw:
            return raw[key]
    return None


def parse_and_normalize_control(text: str, cfg: ControlConfig) -> ParsedControl:
    parser = SimpleKeyValueParser(
        delimiter=cfg.parser.delimiter,
        lowercase_keys=cfg.parser.lowercase_keys,
        trim=cfg.parser.trim,
        comment_prefixes=cfg.parser.comment_prefixes,
    )
    raw_kv = parser.parse(text)

    canonical: Dict[str, Any] = {}
    for canonical_field, raw_keys in cfg.mapping.fields.items():
        val = _pick_first(raw_kv, raw_keys)
        if val is not None:
            canonical[canonical_field] = val

    # Transform business_date if configured
    if cfg.transforms.business_date and "business_date" in canonical:
        tr = cfg.transforms.business_date
        dt = datetime.strptime(str(canonical["business_date"]), tr.input_format)
        canonical["business_date"] = dt.strftime(tr.output_format)

    return ParsedControl(raw_kv=raw_kv, canonical=canonical)