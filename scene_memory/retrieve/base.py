"""Retriever registry + protocol.

A retriever ranks an example's own units against the query. That isolates the
retrieval mechanism from any store implementation, so `scene_query` vs
`baseline_query` is a clean one-variable A/B (spec §3.3).
"""
from __future__ import annotations

from collections.abc import Callable

from ..types import MemoryUnit, Retrieved


class Retriever:
    name: str = "base"

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        raise NotImplementedError


_REGISTRY: dict[str, Callable[[], Retriever]] = {}


def register(name: str):
    def deco(factory: Callable[[], Retriever]):
        _REGISTRY[name] = factory
        return factory
    return deco


def make(name: str) -> Retriever:
    if name not in _REGISTRY:
        raise KeyError(f"unknown retriever {name!r}; have {sorted(_REGISTRY)}")
    return _REGISTRY[name]()


def available() -> list[str]:
    return sorted(_REGISTRY)
