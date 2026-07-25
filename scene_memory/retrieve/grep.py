"""Naive lexical overlap ("grep"): count of shared query tokens (baseline #2)."""
from __future__ import annotations

from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever, register


class Grep(Retriever):
    name = "grep"

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        q = set(tokenize(query))
        ts = {u.id: u.ts for u in units}
        scored = [Retrieved(u.id, float(len(q & set(tokenize(u.text))))) for u in units]
        scored.sort(key=lambda r: (r.score, ts[r.unit_id]), reverse=True)
        return scored[:k]


register("grep")(Grep)
