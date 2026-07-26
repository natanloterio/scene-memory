"""Exact, judge-free retrieval metrics (spec §6, the primary metric)."""
from __future__ import annotations

from collections.abc import Sequence


def recall_at_k(retrieved_ids: Sequence[str], gold_ids: Sequence[str], k: int) -> float:
    """1.0 if any gold unit appears in the top-k, else 0.0."""
    if not gold_ids:
        return 0.0
    gold = set(gold_ids)
    return 1.0 if any(unit_id in gold for unit_id in retrieved_ids[:k]) else 0.0


def mrr(retrieved_ids: Sequence[str], gold_ids: Sequence[str]) -> float:
    """Reciprocal rank of the first gold unit; 0.0 if none retrieved."""
    gold = set(gold_ids)
    for rank, unit_id in enumerate(retrieved_ids, start=1):
        if unit_id in gold:
            return 1.0 / rank
    return 0.0
