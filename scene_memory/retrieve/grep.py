"""Naive lexical overlap ("grep"): count of shared query tokens (baseline #2)."""
from __future__ import annotations

from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever, register


class Grep(Retriever):
    name = "grep"

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        query_tokens = set(tokenize(query))
        ts = {unit.id: unit.ts for unit in units}
        scored = [Retrieved(unit.id, float(len(query_tokens & set(tokenize(unit.text)))))
                  for unit in units]
        scored.sort(key=lambda retrieved: (retrieved.score, ts[retrieved.unit_id]), reverse=True)
        return scored[:k]


register("grep")(Grep)
