"""Evaluation harness: run a retriever over a dataset, aggregate metrics.

Retrieval-recall path is fully offline and judge-free (the primary metric,
spec §6). End-to-end answer accuracy lives elsewhere and needs an LLM client.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .metrics.recall import mrr, recall_at_k
from .retrieve.base import Retriever
from .types import Example

DEFAULT_KS = (1, 3, 5)


@dataclass
class PerExample:
    id: str
    category: str
    mrr: float
    recall: dict[int, float]


@dataclass
class Report:
    retriever: str
    dataset: str
    ks: tuple[int, ...]
    n: int
    overall: dict[str, float]
    by_category: dict[str, dict[str, float]]
    per_example: list[PerExample] = field(default_factory=list)


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def evaluate(
    examples: list[Example],
    retriever: Retriever,
    dataset_name: str,
    ks: tuple[int, ...] = DEFAULT_KS,
) -> Report:
    rows: list[PerExample] = []
    for ex in examples:
        ranked = retriever.retrieve(ex.units, ex.query, max(ks))
        ids = [r.unit_id for r in ranked]
        rows.append(PerExample(
            id=ex.id,
            category=ex.category,
            mrr=mrr(ids, ex.gold_unit_ids),
            recall={k: recall_at_k(ids, ex.gold_unit_ids, k) for k in ks},
        ))

    def agg(subset: list[PerExample]) -> dict[str, float]:
        out = {"mrr": _mean([r.mrr for r in subset])}
        for k in ks:
            out[f"recall@{k}"] = _mean([r.recall[k] for r in subset])
        return out

    cats = sorted({r.category for r in rows})
    return Report(
        retriever=retriever.name,
        dataset=dataset_name,
        ks=ks,
        n=len(rows),
        overall=agg(rows),
        by_category={c: agg([r for r in rows if r.category == c]) for c in cats},
        per_example=rows,
    )
