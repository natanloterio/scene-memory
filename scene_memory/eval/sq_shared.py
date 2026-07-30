"""Shared plumbing for the scene-query eval family.

The regexes, gold conventions and small helpers here moved verbatim from
scene_query.py (which stays the public facade reexporting every name).
`_retrieve_scene` factors the retrieve -> extract -> Scene.from_multi
pipeline that the conversational evals repeated inline; `_by_kind` factors
their per-kind aggregation. Semantics are frozen — published numbers depend
on the exact regexes, cache-name schemes and division guards preserved here.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from ..scene.answer import wants_assistant_facts
from ..scene.assembly import build_scene
from ..scene.scene import Scene
from ..scene.session_facts import extract_session_facts
from ..types import Example, MemoryUnit

_AGG = re.compile(r"\bhow many\b|\bhow much\b|\bnumber of\b|\btotal\b", re.IGNORECASE)

# LongMemEval abstention questions: the GOLD is "not enough information", so a
# correct memory system must abstain — the base metric counts that abstain as a
# miss. `obj_acc_abs` scores it as a hit, reported ALONGSIDE obj_acc (never
# replacing it) to keep every historical number comparable.
_ABSTAIN_GOLD = "the information provided is not enough"

# yes/no question about the user ("Do I…", "Is my…"): the structure can hold
# the premise fact but never the word "yes" — a representation ceiling.
# A wh-word anywhere disqualifies ("Where do I keep…" is not yes/no).
_YESNO_Q = re.compile(
    r"\b(do|does|did|is|are|am|was|were|have|has|had)\s+(i|my|we|our)\b", re.IGNORECASE)
_WH_Q = re.compile(r"\b(what|which|where|when|who|whom|whose|why|how)\b", re.IGNORECASE)

_NEG_OBJ = re.compile(r"\b(no|not|none|never|stopped|quit|haven't|didn't|don't)\b", re.IGNORECASE)

# Progress cadence: every 10 examples, 4-space indent — part of the printed
# CLI output, so both the label format and the cadence are frozen.
_PROGRESS_EVERY = 10


def gold_wants_abstain(gold) -> bool:
    return str(gold or "").strip().lower().startswith(_ABSTAIN_GOLD)


def derive_yesno(query: str, obj: str) -> str | None:
    """EXPLORATORY (dataset-bias caveat: most yes/no golds here are 'Yes', so
    presence->yes exploits the benchmark unless the premise check is real).
    If the query is yes/no-shaped and a slot resolved, derive the polarity from
    the resolved object: negated object -> 'no', else 'yes'. Returns the
    derived answer (with the evidence kept for matching) or None if the query
    is not yes/no-shaped."""
    if _WH_Q.search(query) or not _YESNO_Q.search(query):
        return None
    polarity = "no" if _NEG_OBJ.search(obj or "") else "yes"
    return f"{polarity} ({obj})"


def _kind(query: str) -> str:
    return "count" if _AGG.search(query) else "value"


def _contains(unit: MemoryUnit | None, gold: str, matcher) -> bool:
    return unit is not None and bool(gold) and matcher(unit.text, gold)


def _scene_for(units: list[MemoryUnit], triples: dict, cache: dict) -> Scene:
    key = id(units)                       # MAB shares one pool across questions
    if key not in cache:
        cache[key] = Scene.from_triples(units, triples)
    return cache[key]


def _retrieve_scene(ret, ex: Example, k: int, extract_client, version: str,
                    passes: int = 1,
                    assistant_version: str | None = None) -> tuple[list[MemoryUnit], Scene]:
    """Shared retrieve -> extract -> scene pipeline of the conversational
    evals: top-k SESSIONS, query-agnostic cached fact extraction, multi-slot
    scene. Passing passes=1 explicitly yields the same cache filename as
    omitting the kwarg ({key}.{version}.{model}.json — session_facts only
    appends x{passes} for passes > 1), so unifying here keeps every existing
    cache hit.

    assistant_version (§3c speaker-split composition): when set AND the query
    addresses the assistant (wants_assistant_facts), the scene ingests the
    UNION of the user extractor's facts and the assistant extractor's facts —
    two cached extractions, one scene. Both caches stay independent files; the
    user-fact cache is untouched. Default None keeps every existing call site
    byte-identical.

    O reparo de oração (value_repair) roda entre a extração e a cena: devolve ao
    VALOR os modificadores da sua oração de origem no texto da unidade e o
    complemento preposicional que ficou no rótulo. Determinístico e
    query-agnóstico; sujeito e relação passam intactos, então os slot_keys — e
    com eles o menu e o prompt do seletor — ficam byte-idênticos. O gancho fica
    AQUI (e não em Scene.from_multi) para não alcançar o caminho multi-hop, cuja
    cena é pré-registrada."""
    ranked = ret.retrieve(ex.units, ex.query, k)
    by_id = {unit.id: unit for unit in ex.units}
    top = [by_id[result.unit_id] for result in ranked]
    facts = extract_session_facts(top, extract_client, cache_key=ex.id,
                                  version=version, passes=passes,
                                  progress=False)
    if assistant_version and wants_assistant_facts(ex.query):
        assistant_facts = extract_session_facts(top, extract_client,
                                                cache_key=ex.id,
                                                version=assistant_version,
                                                passes=passes, progress=False)
        facts = {unit.id: list(facts.get(unit.id, []))
                 + list(assistant_facts.get(unit.id, []))
                 for unit in top}                     # new dict — no mutation
    return top, build_scene(top, facts)


def _progress(label: str, i: int, total: int) -> None:
    if (i + 1) % _PROGRESS_EVERY == 0:
        print(f"    {label} {i+1}/{total}")


def _by_kind(rows: list, cols: dict[str, Callable]) -> dict:
    """Per-kind aggregation shared by the reader/narrow/route evals: for each
    `row.kind` the mean of every named column plus the count. Every original
    call site guarded the division with max(1, n) — preserved (the conv
    aggregator divides by n WITHOUT the guard and stays out of here).

    Reads `.kind` rather than `row[0]`: every row type here names that field
    first, and attribute access lets a row be a dataclass (which `asdict`
    serializes with field names) instead of only a NamedTuple."""
    kinds = sorted({row.kind for row in rows})
    by_kind = {}
    for kind in kinds:
        sub = [row for row in rows if row.kind == kind]
        n = len(sub)
        entry = {name: sum(extract(row) for row in sub) / max(1, n)
                 for name, extract in cols.items()}
        entry["n"] = n
        by_kind[kind] = entry
    return by_kind
