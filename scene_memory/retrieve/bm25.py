"""Okapi BM25 over the example's units. Pure Python, no deps (baseline #3)."""
from __future__ import annotations

import math

from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever, register


class BM25(Retriever):
    name = "bm25"

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        docs = [tokenize(unit.text) for unit in units]
        n = len(docs)
        if n == 0:
            return []
        avgdl = sum(len(doc) for doc in docs) / n
        # document frequency
        df: dict[str, int] = {}
        for doc in docs:
            for term in set(doc):
                df[term] = df.get(term, 0) + 1
        query_terms = tokenize(query)
        scored: list[Retrieved] = []
        for unit, doc in zip(units, docs):
            tf: dict[str, int] = {}
            for term in doc:
                tf[term] = tf.get(term, 0) + 1
            dl = len(doc)
            score = 0.0
            for term in query_terms:
                if term not in tf:
                    continue
                idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
                num = tf[term] * (self.k1 + 1)
                den = tf[term] + self.k1 * (1 - self.b + self.b * dl / (avgdl or 1))
                score += idf * num / den
            scored.append(Retrieved(unit.id, score))
        # stable sort: higher score first, then later ts (recency) as tie-break
        ts = {unit.id: unit.ts for unit in units}
        scored.sort(key=lambda retrieved: (retrieved.score, ts[retrieved.unit_id]), reverse=True)
        return scored[:k]


register("bm25")(BM25)
