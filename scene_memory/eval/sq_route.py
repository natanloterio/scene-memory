"""Funnel (scene-narrow) and routed-ladder scene-query evals.

Moved verbatim from scene_query.py (the public facade). Side comments on the
union_top1 guard record measured findings (the 3 losses vs top-5 were
pool-missed evidence) — preserved as-is. scene.query imports stay lazy
(inside the functions), exactly as in the original.
"""
from __future__ import annotations

from typing import NamedTuple

from ..retrieve.base import make as make_retriever
from ..scene.answer import answer_from_scene
from ..scene.query import resolve_query_heuristic
from ..types import Example
from .e2e import obj_match, substring_match_relaxed
from .sq_results import NarrowResult, RouteResult
from .sq_shared import _by_kind, _kind, _progress, _retrieve_scene


class _NarrowRow(NamedTuple):
    """One question of the funnel eval."""
    kind: str
    evidence_hit: bool       # gold contained in SOME returned session
    session_count: int       # how many sessions the funnel returned
    topk_hit: bool           # gold contained in the full top-k (the ceiling)


class _RouteRow(NamedTuple):
    """One question of the routed-ladder eval."""
    kind: str
    hit: bool


def eval_scene_narrow(examples: list[Example], extract_client, select_client,
                      retriever_name: str = "bm25", k: int = 5,
                      version: str = "v4", merge_sim: float = 0.5,
                      union_top1: bool = False,
                      matcher=substring_match_relaxed,
                      progress: bool = True) -> NarrowResult:
    """Scene-guided narrowing: instead of ONE session (session_acc) or all
    top-k, return the sessions of the winning slot's merged POOL — for a
    knowledge-update the evidence is exactly the update's mentions (~2
    sessions). Falls back to the full top-k when no slot resolves (the funnel
    must never lose evidence to an abstention)."""
    from ..scene.query import merged_pool, select_slot_llm
    retriever = make_retriever(retriever_name)
    rows = []
    for index, example in enumerate(examples):
        top, scene = _retrieve_scene(retriever, example, k, extract_client, version)
        slot, _ = select_slot_llm(scene, example.query, select_client)
        if slot is None:
            slot = resolve_query_heuristic(scene, example.query)
        gold = example.gold_answer or ""
        if slot is not None:
            pool = merged_pool(scene, slot, merge_sim)
            by_sess = {value.unit.id: value.unit for value in pool}
            if union_top1 and top and top[0].id not in by_sess:
                by_sess[top[0].id] = top[0]              # hybrid guard: the 3
            sess = list(by_sess.values())                # losses vs top-5 were
        else:                                            # pool-missed evidence
            sess = top                                   # fallback: keep top-k
        rows.append(_NarrowRow(
            kind=_kind(example.query),
            evidence_hit=any(matcher(unit.text, gold) for unit in sess),
            session_count=len(sess),
            topk_hit=any(matcher(unit.text, gold) for unit in top)))
        if progress:
            _progress("narrow", index, len(examples))
    by_kind = _by_kind(rows, {"recall": lambda row: row.evidence_hit,
                              "sessions": lambda row: row.session_count})
    n = len(rows)
    return NarrowResult("scene-narrow", n,
                        sum(row.evidence_hit for row in rows) / n,
                        sum(row.session_count for row in rows) / n,
                        sum(row.topk_hit for row in rows) / n, by_kind)


def eval_routed(examples: list[Example], extract_client, select_client,
                read_client, retriever_name: str = "bm25", k: int = 5,
                version: str = "v4", merge_sim: float = 0.5,
                prev_aware: bool = True,
                matcher=substring_match_relaxed,
                progress: bool = True) -> RouteResult:
    """The ladder, routed automatically by answer format (Frente 1 finding:
    rungs have complementary strengths): COUNT questions -> structural rung
    (beats the reader there), everything else -> scene-reader (generation pays
    only with whole-scene context). One shared retrieval + extraction; scoring
    is per-rung (obj_match for structural, relaxed substring for generated)."""
    from ..scene.query import merged_pool, pick_from_pool, select_slot_llm
    retriever = make_retriever(retriever_name)
    rows = []
    for index, example in enumerate(examples):
        _, scene = _retrieve_scene(retriever, example, k, extract_client, version)
        gold = example.gold_answer or ""
        kind = _kind(example.query)
        if kind == "count":                              # rung 0: structural
            slot, explicit_none = select_slot_llm(scene, example.query, select_client)
            if slot is None and not explicit_none:
                slot = resolve_query_heuristic(scene, example.query)
            cur = (pick_from_pool(merged_pool(scene, slot, merge_sim),
                                  example.query, prev_aware) if slot else None)
            hit = bool(cur) and obj_match(cur.obj, gold)
        else:                                            # rung 2: scene-reader
            ans = answer_from_scene(scene, example.query, read_client)
            hit = matcher(ans, gold)
        rows.append(_RouteRow(kind=kind, hit=hit))
        if progress:
            _progress("route", index, len(examples))
    by_kind = _by_kind(rows, {"acc": lambda row: row.hit})
    n = len(rows)
    return RouteResult("routed-ladder", n, sum(row.hit for row in rows) / n, by_kind)
