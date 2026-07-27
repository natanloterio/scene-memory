"""Conversational scene-query eval (reader-free) vs retrieve-top-1.

Moved from scene_query.py (the public facade). The former inline closure
`agg` is module-level `_agg_conv`; its rows are `_ConvRow` NamedTuples (the
original anonymous 5-tuples were unpacked by underscore-counting). Behavior
frozen: it divides by n WITHOUT a max(1, n) guard (a ZeroDivisionError on an
empty list is observable behavior), and the "top1:bm25" method label is
hardcoded (it ignores retriever_name; the string is published output).
"""
from __future__ import annotations

from typing import NamedTuple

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


class _ConvRow(NamedTuple):
    """One scored question of the conversational eval."""
    kind: str                # "count" | "value"
    session_hit: bool        # returned session contains gold
    obj_hit: bool            # returned OBJECT matches gold (the strict claim)
    abstained: bool          # no slot resolved
    abstain_credit: bool     # obj_hit OR a correct abstain — obj_acc_abs


def _agg_conv(method: str, rows: list[_ConvRow]) -> ConvResult:
    by_kind = {}
    for kind in sorted({row.kind for row in rows}):
        sub = [row for row in rows if row.kind == kind]
        n = len(sub)
        by_kind[kind] = {"session": sum(row.session_hit for row in sub) / n,
                         "obj": sum(row.obj_hit for row in sub) / n,
                         "abstain": sum(row.abstained for row in sub) / n,
                         "obj_abs": sum(row.abstain_credit for row in sub) / n,
                         "n": n}
    n = len(rows)            # no max(1, n) guard on purpose — frozen behavior
    return ConvResult(method, n,
                      sum(row.session_hit for row in rows) / n,
                      sum(row.obj_hit for row in rows) / n,
                      sum(row.abstain_credit for row in rows) / n,
                      sum(row.abstained for row in rows) / n, by_kind)


def eval_scene_query_conv(examples: list[Example], client, retriever_name: str = "bm25",
                          k: int = 5, matcher=substring_match_relaxed,
                          version: str = "v2", merge_sim: float | None = 0.5,
                          select_client=None, prev_aware: bool = False,
                          yesno: bool = False, strict_select: bool = False,
                          extract_passes: int = 1,
                          assistant_version: str | None = None,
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
    retriever = make_retriever(retriever_name)
    scene_rows, top1_rows = [], []
    for index, example in enumerate(examples):
        scene_row, top1_row = conv_row_pair(
            retriever, example, client, k=k, matcher=matcher, version=version,
            merge_sim=merge_sim, select_client=select_client,
            prev_aware=prev_aware, yesno=yesno, strict_select=strict_select,
            extract_passes=extract_passes, assistant_version=assistant_version)
        scene_rows.append(scene_row)
        top1_rows.append(top1_row)
        if progress:
            _progress("scene-query-conv", index, len(examples))

    return _agg_conv("scene-query", scene_rows), _agg_conv("top1:bm25", top1_rows)


def conv_row_pair(retriever, example: Example, client,
                  k: int = 5, matcher=substring_match_relaxed,
                  version: str = "v2", merge_sim: float | None = 0.5,
                  select_client=None, prev_aware: bool = False,
                  yesno: bool = False, strict_select: bool = False,
                  extract_passes: int = 1,
                  assistant_version: str | None = None) -> tuple[_ConvRow, _ConvRow]:
    """One question of the conversational eval — the exact per-example body of
    eval_scene_query_conv, extracted verbatim so parallel runners score a
    question IDENTICALLY to the frozen sequential loop."""
    top, scene = _retrieve_scene(retriever, example, k, client, version,
                                 passes=extract_passes,
                                 assistant_version=assistant_version)
    if select_client is not None:                                    # LLM query->slot
        cur = resolve_query_llm_select(scene, example.query, select_client,
                                       merge_sim=merge_sim if merge_sim else 0.5,
                                       prev_aware=prev_aware,
                                       strict=strict_select)
    elif merge_sim is not None:
        cur = resolve_query_merged(scene, example.query, merge_sim=merge_sim,
                                   prev_aware=prev_aware)  # SlotValue|None
    else:
        slot = resolve_query_heuristic(scene, example.query)
        cur = slot.current if slot and slot.current else None
    gold = example.gold_answer or ""
    obj = cur.obj if cur else ""
    if yesno and cur is not None:
        obj = derive_yesno(example.query, obj) or obj
    obj_hit = bool(cur) and obj_match(obj, gold)
    scene_row = _ConvRow(
        kind=_kind(example.query),
        session_hit=bool(cur) and matcher(cur.unit.text, gold),
        obj_hit=obj_hit,
        abstained=cur is None,
        abstain_credit=obj_hit or (cur is None and gold_wants_abstain(gold)))
    top1_unit = top[0] if top else None
    top1_row = _ConvRow(
        kind=_kind(example.query),
        session_hit=bool(top1_unit) and matcher(top1_unit.text, gold),
        obj_hit=False, abstained=False, abstain_credit=False)
    return scene_row, top1_row


def eval_scene_query_conv_rows(examples: list[Example], client_factory,
                               retriever_name: str = "bm25", k: int = 5,
                               matcher=substring_match_relaxed,
                               version: str = "v2", merge_sim: float | None = 0.5,
                               select_factory=None, prev_aware: bool = False,
                               yesno: bool = False, strict_select: bool = False,
                               extract_passes: int = 1,
                               assistant_version: str | None = None,
                               workers: int = 1, progress: bool = True):
    """Parallel-capable conversational eval with per-id rows.

    Scoring is conv_row_pair — identical to the frozen loop. `workers` threads
    share nothing but the on-disk extraction cache (per-example files, so
    thread-exclusive); each worker builds its OWN clients via the factories,
    because extraction mutates client.seed per pass. Results land in a
    pre-sized list indexed by dataset position, so the output is byte-stable
    for any worker count — parallelism changes wall-clock, never the result.

    Returns (scene ConvResult, top1 ConvResult, rows) where rows carry the
    per-question fields the paired evals consume, in dataset order."""
    pair_results: list[tuple[_ConvRow, _ConvRow] | None] = [None] * len(examples)

    def run_slice(indices: list[int]) -> None:
        retriever = make_retriever(retriever_name)
        client = client_factory()
        select_client = select_factory() if select_factory else None
        for count, index in enumerate(indices):
            pair_results[index] = conv_row_pair(
                retriever, examples[index], client, k=k, matcher=matcher,
                version=version, merge_sim=merge_sim,
                select_client=select_client, prev_aware=prev_aware,
                yesno=yesno, strict_select=strict_select,
                extract_passes=extract_passes,
                assistant_version=assistant_version)
            if progress and workers <= 1:
                _progress("scene-query-conv", count, len(indices))

    if workers <= 1:
        run_slice(list(range(len(examples))))
    else:
        from concurrent.futures import ThreadPoolExecutor
        slices = [list(range(len(examples)))[start::workers] for start in range(workers)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(run_slice, slices):
                pass                       # propaga exceções dos workers

    scene_rows = [pair[0] for pair in pair_results]
    top1_rows = [pair[1] for pair in pair_results]
    rows = [{"id": example.id, "category": example.category,
             "kind": scene_row.kind, "session_hit": scene_row.session_hit,
             "obj_hit": scene_row.obj_hit, "abstained": scene_row.abstained,
             "abstain_credit": scene_row.abstain_credit}
            for example, (scene_row, _top1) in zip(examples, pair_results)]
    return (_agg_conv("scene-query", scene_rows),
            _agg_conv("top1:bm25", top1_rows), rows)
