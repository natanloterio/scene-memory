"""Reader-based scene-query evals: micro-reader (slot pool) and scene-reader.

Moved verbatim from scene_query.py (the public facade). The scene.answer /
scene.query imports stay lazy (inside the functions), exactly as in the
original — moving them to module top is a behavior change we don't need.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from ..retrieve.base import make as make_retriever
from ..scene.answer import answer_from_scene
from ..scene.query import resolve_query_heuristic
from ..types import Example
from .e2e import is_unscoreable_gold, substring_match_relaxed
from .sq_results import ReaderResult, SlotReaderResult
from .sq_shared import _by_kind, _kind, _progress, _retrieve_scene, gold_wants_abstain


class _SlotReadRow(NamedTuple):
    """One question of the slot-reader eval."""
    kind: str
    hit: bool
    abstained: bool          # no slot, or the reader answered "unknown"
    abstain_credit: bool     # hit OR a correct abstain — acc_abs


@dataclass
class _ReadRow:
    """One question of the scene-reader eval.

    `id`/`category` ride along so a paired comparison against the raw reader
    is possible — the prereg's H1 criterion is a CI90 on a PAIRED difference,
    which aggregates alone cannot produce. A dataclass, not a NamedTuple, so
    `asdict` gives the `--out` JSON named fields instead of a positional array."""
    kind: str
    hit: bool
    id: str = ""
    category: str = ""
    unscoreable: bool = False
    pred: str = ""          # what was actually answered; without it a failed
                            # row cannot be diagnosed without a full re-run


def eval_slot_reader(examples: list[Example], extract_client, select_client,
                     read_client, retriever_name: str = "bm25", k: int = 5,
                     version: str = "v4", merge_sim: float = 0.5,
                     strict: bool = True, matcher=substring_match_relaxed,
                     progress: bool = True) -> SlotReaderResult:
    """Micro-reader over the WINNING slot's merged pool (~10-50 words).

    Pipeline: retrieve top-k -> cached extraction -> scene -> LLM slot select
    (strict: an explicit -1 abstains) -> merged pool -> tiny reader GENERATES
    the answer ("unknown" allowed). Judge-free (relaxed substring), NOT
    reader-free — the point is the cost-accuracy spot between pure structure
    and the 550-word scene-reader."""
    from ..scene.answer import answer_from_pool, render_pool
    from ..scene.query import merged_pool, select_slot_llm
    retriever = make_retriever(retriever_name)
    rows, words = [], 0
    for index, example in enumerate(examples):
        _, scene = _retrieve_scene(retriever, example, k, extract_client, version)
        slot, explicit_none = select_slot_llm(scene, example.query, select_client)
        if slot is None and not (strict and explicit_none):
            slot = resolve_query_heuristic(scene, example.query)
        gold = example.gold_answer or ""
        if slot is None:
            abstained, hit = True, False
        else:
            pool = merged_pool(scene, slot, merge_sim)
            label = f"{slot.subject} | {slot.relation}"
            words += len(render_pool(pool, label).split())
            ans = (answer_from_pool(pool, example.query, read_client,
                                    label=label) or "").strip()
            abstained = ans.lower().startswith("unknown")
            hit = (not abstained) and matcher(ans, gold)
        rows.append(_SlotReadRow(
            kind=_kind(example.query), hit=hit, abstained=abstained,
            abstain_credit=hit or (abstained and gold_wants_abstain(gold))))
        if progress:
            _progress("slot-reader", index, len(examples))
    by_kind = _by_kind(rows, {"acc": lambda row: row.hit})
    n = len(rows)
    return SlotReaderResult("slot-reader", n,
                            sum(row.hit for row in rows) / n,
                            sum(row.abstain_credit for row in rows) / n,
                            sum(row.abstained for row in rows) / n,
                            by_kind, words / max(1, n))


def _compose_assistant(retriever, example, k, extract_client, user_version,
                       assistant_version, extract_passes):
    """Scene from the union of the USER extractor's facts and the ASSISTANT
    extractor's facts, per unit — two cached extractions, one scene."""
    from ..scene.scene import Scene
    from ..scene.session_facts import extract_session_facts
    ranked = retriever.retrieve(example.units, example.query, k)
    by_id = {unit.id: unit for unit in example.units}
    top = [by_id[result.unit_id] for result in ranked]
    user_facts = extract_session_facts(top, extract_client, cache_key=example.id,
                                       version=user_version, passes=extract_passes,
                                       progress=False)
    assistant_facts = extract_session_facts(top, extract_client, cache_key=example.id,
                                            version=assistant_version,
                                            passes=extract_passes, progress=False)
    merged = {unit.id: list(user_facts.get(unit.id, []))
              + list(assistant_facts.get(unit.id, []))
              for unit in top}
    return Scene.from_multi(top, merged)


def eval_scene_reader(examples: list[Example], extract_client, read_client,
                      retriever_name: str = "bm25", k: int = 5, version: str = "v2",
                      extract_passes: int = 1, gate_assistant: bool = False,
                      assistant_version: str | None = None,
                      matcher=substring_match_relaxed, progress: bool = True) -> ReaderResult:
    """Read the COMPRESSED scene (not the raw sessions) and generate the answer.
    Judge-free (substring match), but NOT reader-free — the point is that reading
    the deconflicted scene beats reading the raw top-k at a fraction of the input."""
    from ..scene.answer import render_scene, wants_assistant_facts
    retriever = make_retriever(retriever_name)
    rows, words = [], 0
    for index, example in enumerate(examples):
        _, scene = _retrieve_scene(retriever, example, k, extract_client, version,
                                   passes=extract_passes)
        include = (not gate_assistant) or wants_assistant_facts(example.query)
        if assistant_version and include:
            # speaker-split composition (§3c): user facts stay on the untouched
            # v4 cache; assistant facts come from the a1 extractor, fetched ONLY
            # for questions that address the assistant.
            scene = _compose_assistant(retriever, example, k, extract_client,
                                       version, assistant_version, extract_passes)
        words += len(render_scene(scene, include_assistant=include).split())
        ans = answer_from_scene(scene, example.query, read_client,
                                gate_assistant=gate_assistant)
        gold = example.gold_answer or ""
        rows.append(_ReadRow(kind=_kind(example.query), hit=matcher(ans, gold),
                             id=example.id, category=example.category,
                             unscoreable=is_unscoreable_gold(gold),
                             pred=str(ans)))
        if progress:
            _progress("scene-reader", index, len(examples))
    by_kind = _by_kind(rows, {"acc": lambda row: row.hit})
    n = len(rows)
    scoreable = [row for row in rows if not row.unscoreable]
    return ReaderResult("scene-reader", n, sum(row.hit for row in rows) / n,
                        by_kind, words / max(1, n), retriever=retriever_name,
                        per_example=rows, n_unscoreable=n - len(scoreable),
                        acc_scoreable=(sum(row.hit for row in scoreable) / len(scoreable)
                                       if scoreable else 0.0))
