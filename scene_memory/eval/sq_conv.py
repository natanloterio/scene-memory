"""Conversational scene-query eval (reader-free) vs retrieve-top-1.

Moved verbatim from scene_query.py (the public facade). The former inline
closure `agg` is now module-level `_agg_conv` with its body copied literally:
it divides by n WITHOUT a max(1, n) guard (a ZeroDivisionError on an empty
list is observable behavior) and unpacks the 5-position row tuples
positionally — both preserved exactly, as is the hardcoded "top1:bm25"
method label (it ignores retriever_name; the string is published output).
"""
from __future__ import annotations

from ..retrieve.base import make as make_retriever
from ..scene.query import (
    resolve_query_heuristic,
    resolve_query_llm_select,
    resolve_query_merged,
)
from ..types import Example
from .e2e import obj_match, substring_match_relaxed
from .sq_results import ConvResult
from .sq_shared import (
    _kind,
    _progress,
    _retrieve_scene,
    derive_yesno,
    gold_wants_abstain,
)


def _agg_conv(method, rows) -> ConvResult:
    kinds = sorted({k for k, *_ in rows})
    by_kind = {}
    for kd in kinds:
        sub = [r[1:] for r in rows if r[0] == kd]
        n = len(sub)
        by_kind[kd] = {"session": sum(s for s, *_ in sub) / n,
                       "obj": sum(o for _, o, *_ in sub) / n,
                       "abstain": sum(a for _, _, a, _ in sub) / n,
                       "obj_abs": sum(b for *_, b in sub) / n, "n": n}
    n = len(rows)
    return ConvResult(method, n,
                      sum(s for _, s, _, _, _ in rows) / n,
                      sum(o for _, _, o, _, _ in rows) / n,
                      sum(b for _, _, _, _, b in rows) / n,
                      sum(a for _, _, _, a, _ in rows) / n, by_kind)


def eval_scene_query_conv(examples: list[Example], client, retriever_name: str = "bm25",
                          k: int = 5, matcher=substring_match_relaxed,
                          version: str = "v2", merge_sim: float | None = 0.5,
                          select_client=None, prev_aware: bool = False,
                          yesno: bool = False, strict_select: bool = False,
                          extract_passes: int = 1,
                          progress: bool = True) -> tuple[ConvResult, ConvResult]:
    """Conversational scene-query (reader-free) vs retrieve-top-1, head to head.

    For each question: retrieve top-k SESSIONS, extract user-facts from each
    (query-agnostic, cached), build a multi-slot scene, resolve the query to a
    slot, and take slot.current. Two judge-free scores:
      - session_acc: does the returned session contain the gold answer?
      - obj_acc: does the extracted current OBJECT match gold? (purely
        structural — no reader, no session text — the strongest claim)
    Baseline top1 gets session_acc on the same basis (obj_acc N/A -> session).
    Segmented count vs value ("how many/much" is a count-update).
    """
    ret = make_retriever(retriever_name)
    srows, trows = [], []
    for i, ex in enumerate(examples):
        top, scene = _retrieve_scene(ret, ex, k, client, version,
                                     passes=extract_passes)
        if select_client is not None:                                    # LLM query->slot
            cur = resolve_query_llm_select(scene, ex.query, select_client,
                                           merge_sim=merge_sim if merge_sim else 0.5,
                                           prev_aware=prev_aware,
                                           strict=strict_select)
        elif merge_sim is not None:
            cur = resolve_query_merged(scene, ex.query, merge_sim=merge_sim,
                                       prev_aware=prev_aware)  # SlotValue|None
        else:
            slot = resolve_query_heuristic(scene, ex.query)
            cur = slot.current if slot and slot.current else None
        gold = ex.gold_answer or ""
        obj = cur.obj if cur else ""
        if yesno and cur is not None:
            obj = derive_yesno(ex.query, obj) or obj
        obj_hit = bool(cur) and obj_match(obj, gold)
        srows.append((_kind(ex.query),
                      bool(cur) and matcher(cur.unit.text, gold),
                      obj_hit,
                      cur is None,
                      obj_hit or (cur is None and gold_wants_abstain(gold))))
        t1 = top[0] if top else None
        trows.append((_kind(ex.query), bool(t1) and matcher(t1.text, gold),
                      False, False, False))
        if progress:
            _progress("scene-query-conv", i, len(examples))

    return _agg_conv("scene-query", srows), _agg_conv("top1:bm25", trows)
