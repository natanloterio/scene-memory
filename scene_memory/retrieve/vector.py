"""Offline vector RAG baseline (baseline #1-ish).

Uses a deterministic hashing bag-of-words embedding so it runs with zero deps
and no API key. It is intentionally weak — a placeholder for a real embedder
(sentence-transformers / API). Swap `HashingEmbedder` for a real one later;
the harness contract does not change. Keep the SAME embedder across every
condition when you do (MemDelta lesson, spec §9).
"""
from __future__ import annotations

import hashlib
import math

from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever, register


def _stable_hash(tok: str) -> int:
    # built-in hash() is per-process randomized; use a stable digest instead
    return int.from_bytes(hashlib.md5(tok.encode("utf-8")).digest()[:8], "big")


class HashingEmbedder:
    def __init__(self, dim: int = 512):
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in tokenize(text):
            v[_stable_hash(tok) % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class VectorRAG(Retriever):
    name = "vector"

    def __init__(self, embedder: HashingEmbedder | None = None):
        self.embedder = embedder or HashingEmbedder()

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        query_vec = self.embedder.embed(query)
        ts = {unit.id: unit.ts for unit in units}
        scored = [Retrieved(unit.id, _cos(query_vec, self.embedder.embed(unit.text)))
                  for unit in units]
        scored.sort(key=lambda retrieved: (retrieved.score, ts[retrieved.unit_id]), reverse=True)
        return scored[:k]


register("vector")(VectorRAG)
