# src/api_di_framework/core/plugins.py
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Type, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class PluginSpec:
    """
    Plugin resolution order:
      1) registry lookup by short name (e.g., "simple_kv")
      2) dotted path import (e.g., "my_pkg.parsers:MyParser")
    """
    name: Optional[str] = None
    dotted_path: Optional[str] = None
    config: Dict[str, Any] | None = None


class PluginRegistry:
    def __init__(self) -> None:
        self._factories: Dict[str, Callable[..., Any]] = {}

    def register(self, name: str, factory: Callable[..., Any]) -> None:
        if name in self._factories:
            raise ValueError(f"Plugin already registered: {name}")
        self._factories[name] = factory

    def create(self, spec: PluginSpec, expected_type: Type[T], **kwargs: Any) -> T:
        if spec.name:
            if spec.name not in self._factories:
                raise ValueError(f"Unknown plugin name: {spec.name}")
            obj = self._factories[spec.name](**(spec.config or {}), **kwargs)
            if not isinstance(obj, expected_type):
                raise TypeError(f"Plugin '{spec.name}' is not of expected type: {expected_type.__name__}")
            return obj

        if spec.dotted_path:
            obj = _load_from_dotted_path(spec.dotted_path, spec.config or {}, **kwargs)
            if not isinstance(obj, expected_type):
                raise TypeError(f"Plugin '{spec.dotted_path}' is not of expected type: {expected_type.__name__}")
            return obj

        raise ValueError("PluginSpec requires either name or dotted_path")


def _load_from_dotted_path(dotted: str, config: Dict[str, Any], **kwargs: Any) -> Any:
    """
    Supports:
      - "package.module:ClassName"
      - "package.module:function_factory"
    """
    if ":" not in dotted:
        raise ValueError("dotted_path must be in form 'package.module:Symbol'")
    module_name, symbol = dotted.split(":", 1)
    mod = importlib.import_module(module_name)
    obj = getattr(mod, symbol)

    if callable(obj):
        # If it's a class, calling constructs it. If it's a factory function, calling returns instance.
        return obj(**config, **kwargs)

    raise TypeError(f"Dotted symbol is not callable: {dotted}")