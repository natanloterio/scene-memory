"""Classic scene-query eval (triples-based) and the retrieve-top-1 baseline.

This pipeline differs from the conversational one: Scene.from_triples via
`_scene_for` (one pool shared across questions), NOT the per-question
retrieve -> extract -> from_multi funnel — so it deliberately does not use
`_retrieve_scene`. Moved verbatim from scene_query.py (the public facade).
"""
from __future__ import annotations

from typing import NamedTuple

from ..retrieve.base import make as make_retriever
from ..scene.query import (merged_pool, pick_from_pool, relation_signal,
                           resolve_query_heuristic, resolve_query_llm)
from ..types import Example
from .e2e import substring_match
from .sq_results import SQResult
from .sq_shared import _contains, _scene_for


class _CatRow(NamedTuple):
    """One scored question of the triples-based eval."""
    category: str            # e.g. "conflict" | "stable"
    hit: bool                # returned fact contains gold
    abstained: bool          # no slot / no retrieval


def _aggregate(method: str, rows: list[_CatRow]) -> SQResult:
    by_cat = {}
    for cat in sorted({row.category for row in rows}):
        sub = [row for row in rows if row.category == cat]
        n = len(sub)
        by_cat[cat] = {
            "acc": sum(row.hit for row in sub) / n if n else 0.0,
            "abstain": sum(row.abstained for row in sub) / n if n else 0.0,
            "n": n,
        }
    n = len(rows)
    return SQResult(
        method=method,
        n=n,
        overall=sum(row.hit for row in rows) / n if n else 0.0,
        abstain=sum(row.abstained for row in rows) / n if n else 0.0,
        by_category=by_cat,
    )


def eval_scene_query(examples: list[Example], triples: dict, client=None,
                     matcher=substring_match, fallback_retriever: str | None = None,
                     merge_sim: float | None = None,
                     blind_fallback: bool = False) -> SQResult:
    """Resolve each query to a slot and score the returned unit.

    client=None -> heuristic query resolver (zero-LLM, isolates the index).
    client set  -> LLM query-side extraction with heuristic fallback.
    fallback_retriever -> on abstain, use that retriever's top-1 (the hybrid).
    merge_sim -> S1: answer from the sibling-merged pool around the winning
      slot (newest value across same-subject relation variants), repairing
      extractor-split slots instead of trusting one shard.
    blind_fallback -> S4: a winning slot with NO relation signal for the query
      (subject-only match, recency lottery) is treated as an abstain — the
      scene annotates retrieval, it does not overrule it blindly. Pair with
      fallback_retriever so those questions are answered from top-1.
    """
    scenes: dict = {}
    retriever = make_retriever(fallback_retriever) if fallback_retriever else None
    method = ("scene+fallback" if retriever
              else ("scene-query-llm" if client else "scene-query"))
    method += ("+merge" if merge_sim is not None else "")
    method += ("+blind" if blind_fallback else "")
    rows = []
    for example in examples:
        scene = _scene_for(example.units, triples, scenes)
        slot = (resolve_query_llm(scene, example.query, client) if client
                else resolve_query_heuristic(scene, example.query))
        if slot is not None and blind_fallback and not relation_signal(slot, example.query):
            slot = None                   # blind regime: don't answer from the scene
        abstain = slot is None
        cur = None
        if slot is not None:
            value = (pick_from_pool(merged_pool(scene, slot, merge_sim))
                     if merge_sim is not None else slot.current)
            cur = value.unit if value else None
        if abstain and retriever is not None:
            ranked = retriever.retrieve(example.units, example.query, 1)
            if ranked:
                cur = {unit.id: unit for unit in example.units}[ranked[0].unit_id]
                abstain = False           # the hybrid answered via fallback
        rows.append(_CatRow(category=example.category,
                            hit=_contains(cur, example.gold_answer or "", matcher),
                            abstained=abstain))
    return _aggregate(method, rows)


def eval_retrieve_top1(examples: list[Example], retriever_name: str = "bm25",
                       matcher=substring_match) -> SQResult:
    """Baseline: does the single top-1 retrieved fact contain gold? Same
    judge-free basis as scene-query, so the two are directly comparable."""
    retriever = make_retriever(retriever_name)
    rows = []
    for example in examples:
        ranked = retriever.retrieve(example.units, example.query, 1)
        cur = ({unit.id: unit for unit in example.units}[ranked[0].unit_id]
               if ranked else None)
        rows.append(_CatRow(category=example.category,
                            hit=_contains(cur, example.gold_answer or "", matcher),
                            abstained=False))
    return _aggregate(f"top1:{retriever_name}", rows)
