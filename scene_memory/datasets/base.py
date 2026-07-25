"""Dataset registry. A dataset is just a callable returning a list[Example]."""
from __future__ import annotations

from collections.abc import Callable

from ..types import Example

_REGISTRY: dict[str, Callable[[], list[Example]]] = {}


def register(name: str):
    def deco(fn: Callable[[], list[Example]]):
        _REGISTRY[name] = fn
        return fn
    return deco


def load(name: str) -> list[Example]:
    if name not in _REGISTRY:
        raise KeyError(f"unknown dataset {name!r}; have {sorted(_REGISTRY)}")
    return _REGISTRY[name]()


def available() -> list[str]:
    return sorted(_REGISTRY)
