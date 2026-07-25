"""Parametric candidate retriever — the search space is its config, not new code.

Score for unit i:

    score_i = base_i * (1 + w_r * recency_i)  +  w_e * gate_i * |ent(q) ∩ ent(u_i)|

- `base_i`   lexical relevance (BM25 or grep).
- `recency_i` rank-based recency in [0,1] (newest = 1). It is a *multiplier* on
  relevance, not an additive term — so filler units (base≈0) are never lifted by
  being recent. This mirrors Mem0's decay-as-re-ranking and the warmth prior
  from the controller diagram.
- `w_e` boosts units sharing a (naive) entity with the query; gated by base>0.

w_r = w_e = 0 reduces to plain BM25/grep — i.e. the baseline is a point in this
same space, which keeps the comparison honest (one-variable moves).
"""
from __future__ import annotations

from ..scene.resolver import entities as naive_entities
from ..text import tokenize
from ..types import MemoryUnit, Retrieved
from .base import Retriever
from .bm25 import BM25
from .grep import Grep


class Candidate(Retriever):
    def __init__(self, lexical: str = "bm25", w_r: float = 0.0, w_e: float = 0.0,
                 k1: float = 1.5, b: float = 0.75):
        self.cfg = {"lexical": lexical, "w_r": w_r, "w_e": w_e, "k1": k1, "b": b}
        self.base: Retriever = BM25(k1, b) if lexical == "bm25" else Grep()
        self.w_r = w_r
        self.w_e = w_e
        self.name = f"cand[{lexical},w_r={w_r},w_e={w_e}]"

    def retrieve(self, units: list[MemoryUnit], query: str, k: int) -> list[Retrieved]:
        base = {r.unit_id: r.score for r in self.base.retrieve(units, query, len(units))}
        n = len(units)
        # rank-based recency in [0,1]: newest ts -> 1.0
        order = sorted(units, key=lambda u: u.ts)
        rec = {u.id: (i / (n - 1) if n > 1 else 0.0) for i, u in enumerate(order)}
        q_ents = naive_entities(query) | (set(tokenize(query)) if self.w_e else set())
        ts = {u.id: u.ts for u in units}
        out: list[Retrieved] = []
        for u in units:
            b = base.get(u.id, 0.0)
            gate = 1.0 if b > 0 else 0.0
            ent = len(q_ents & naive_entities(u.text)) if self.w_e else 0
            s = b * (1.0 + self.w_r * rec[u.id]) + self.w_e * gate * ent
            out.append(Retrieved(u.id, s))
        out.sort(key=lambda r: (r.score, ts[r.unit_id]), reverse=True)
        return out[:k]
