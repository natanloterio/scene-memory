"""Scene-as-query retriever — STAGE 0 STUB (spec §3, §7 E1).

The real version builds an active subgraph (resolved entities + relations +
open slots) and retrieves anchored on entity identity. This stub does the
crudest possible version: BM25 plus a small boost for units that share a
naive "entity" with the query. With the naive resolver it will roughly tie
BM25 — which is the *correct* pre-resolution baseline. The whole bet is that
this gap opens up only once real entity resolution (Stage 1) lands.

Keeping it here means the A/B harness (`scene` vs `bm25`) runs today and the
"no lift yet" result is honest and visible, not hidden.
"""
from __future__ import annotations

from ..scene.resolver import entities as naive_entities
from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever, register
from .bm25 import BM25


class SceneStub(Retriever):
    name = "scene_stub"

    def __init__(self, entity_boost: float = 0.5):
        self.bm25 = BM25()
        self.entity_boost = entity_boost

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        base_scores = {retrieved.unit_id: retrieved.score
                       for retrieved in self.bm25.retrieve(units, query, len(units))}
        q_ents = naive_entities(query) | set(tokenize(query))
        ts = {unit.id: unit.ts for unit in units}
        scored = []
        for unit in units:
            unit_ents = naive_entities(unit.text)
            boost = self.entity_boost * len(q_ents & unit_ents)
            scored.append(Retrieved(unit.id, base_scores.get(unit.id, 0.0) + boost))
        scored.sort(key=lambda retrieved: (retrieved.score, ts[retrieved.unit_id]), reverse=True)
        return scored[:k]


register("scene_stub")(SceneStub)
