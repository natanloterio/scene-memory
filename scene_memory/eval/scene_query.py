"""Scene-query evaluation — does indexing INTO the scene return the CURRENT fact?

Judge-free AND reader-free. For each query we resolve a slot and check whether
the slot's CURRENT unit contains the gold answer (substring). This isolates the
memory substrate: no reader to disambiguate, no top-k ordering — the index
itself must return the up-to-date value.

Head-to-head, on the SAME judge-free basis ("does the single returned fact
contain gold?"):
  - retrieve-top1  : highest-lexical-overlap fact (BM25/grep). On a conflict
                     slot the stale and current facts both match lexically.
  - scene-query    : slot.current — validity resolved structurally.
  - scene+fallback : scene-query, falling back to top-1 when the scene abstains
                     (the practical hybrid).

The conflict subset is the whole point: if scene-query >> top1 there, structural
validity beats lexical ranking at returning what is CURRENTLY true.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..eval.e2e import substring_match
from ..retrieve.base import make as make_retriever
from ..scene.query import resolve_query_heuristic, resolve_query_llm
from ..scene.scene import Scene
from ..types import Example, MemoryUnit


@dataclass
class SQResult:
    method: str
    n: int
    overall: float          # accuracy: returned fact contains gold
    abstain: float          # fraction with no slot / no retrieval
    by_category: dict       # cat -> {"acc":.., "abstain":.., "n":..}


def _contains(unit: MemoryUnit | None, gold: str, matcher) -> bool:
    return unit is not None and bool(gold) and matcher(unit.text, gold)


def _aggregate(method: str, rows: list[tuple[str, bool, bool]]) -> SQResult:
    cats = sorted({c for c, _, _ in rows})
    by_cat = {}
    for c in cats:
        sub = [(h, a) for cc, h, a in rows if cc == c]
        n = len(sub)
        by_cat[c] = {
            "acc": sum(h for h, _ in sub) / n if n else 0.0,
            "abstain": sum(a for _, a in sub) / n if n else 0.0,
            "n": n,
        }
    n = len(rows)
    return SQResult(
        method=method,
        n=n,
        overall=sum(h for _, h, _ in rows) / n if n else 0.0,
        abstain=sum(a for _, _, a in rows) / n if n else 0.0,
        by_category=by_cat,
    )


def _scene_for(units: list[MemoryUnit], triples: dict, cache: dict) -> Scene:
    key = id(units)                       # MAB shares one pool across questions
    if key not in cache:
        cache[key] = Scene.from_triples(units, triples)
    return cache[key]


def eval_scene_query(examples: list[Example], triples: dict, client=None,
                     matcher=substring_match, fallback_retriever: str | None = None) -> SQResult:
    """Resolve each query to a slot and score the slot's CURRENT unit.

    client=None -> heuristic query resolver (zero-LLM, isolates the index).
    client set  -> LLM query-side extraction with heuristic fallback.
    fallback_retriever -> on abstain, use that retriever's top-1 (the hybrid).
    """
    scenes: dict = {}
    ret = make_retriever(fallback_retriever) if fallback_retriever else None
    method = "scene+fallback" if ret else ("scene-query-llm" if client else "scene-query")
    rows = []
    for ex in examples:
        scene = _scene_for(ex.units, triples, scenes)
        slot = (resolve_query_llm(scene, ex.query, client) if client
                else resolve_query_heuristic(scene, ex.query))
        abstain = slot is None
        cur = slot.current.unit if slot and slot.current else None
        if abstain and ret is not None:
            ranked = ret.retrieve(ex.units, ex.query, 1)
            if ranked:
                cur = {u.id: u for u in ex.units}[ranked[0].unit_id]
                abstain = False           # the hybrid answered via fallback
        rows.append((ex.category, _contains(cur, ex.gold_answer or "", matcher), abstain))
    return _aggregate(method, rows)


def eval_retrieve_top1(examples: list[Example], retriever_name: str = "bm25",
                       matcher=substring_match) -> SQResult:
    """Baseline: does the single top-1 retrieved fact contain gold? Same
    judge-free basis as scene-query, so the two are directly comparable."""
    ret = make_retriever(retriever_name)
    rows = []
    for ex in examples:
        ranked = ret.retrieve(ex.units, ex.query, 1)
        cur = {u.id: u for u in ex.units}[ranked[0].unit_id] if ranked else None
        rows.append((ex.category, _contains(cur, ex.gold_answer or "", matcher), False))
    return _aggregate(f"top1:{retriever_name}", rows)
