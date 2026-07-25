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
        docs = [tokenize(u.text) for u in units]
        n = len(docs)
        if n == 0:
            return []
        avgdl = sum(len(d) for d in docs) / n
        # document frequency
        df: dict[str, int] = {}
        for d in docs:
            for t in set(d):
                df[t] = df.get(t, 0) + 1
        q = tokenize(query)
        scored: list[Retrieved] = []
        for u, d in zip(units, docs):
            tf: dict[str, int] = {}
            for t in d:
                tf[t] = tf.get(t, 0) + 1
            dl = len(d)
            score = 0.0
            for t in q:
                if t not in tf:
                    continue
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                num = tf[t] * (self.k1 + 1)
                den = tf[t] + self.k1 * (1 - self.b + self.b * dl / (avgdl or 1))
                score += idf * num / den
            scored.append(Retrieved(u.id, score))
        # stable sort: higher score first, then later ts (recency) as tie-break
        ts = {u.id: u.ts for u in units}
        scored.sort(key=lambda r: (r.score, ts[r.unit_id]), reverse=True)
        return scored[:k]


register("bm25")(BM25)
