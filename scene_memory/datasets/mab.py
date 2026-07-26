"""MemoryAgentBench — FactConsolidation (Conflict Resolution) loader.

Real data (ai-hyz/MemoryAgentBench). We evaluate the RETRIEVAL-RECALL PROXY,
not MAB's official answer-accuracy: units = the numbered facts; gold = the
evidence line that supports the gold answer; category = conflict|stable by
whether the (subject, relation) is updated elsewhere in the list.

Why a proxy: MAB scores `substring_exact_match` of a *reader's answer*, which
needs an LLM. Retrieval recall over the derived gold line is judge-free and
directly measures the mechanism we iterate on. It is a proxy — labelled as such.

Gold derivation (single-hop):
  1. candidate lines = facts containing the gold answer string.
  2. gold line = candidate with max token-overlap with the question; ties ->
     the LATEST line index (FactConsolidation's correct value is the newest).
  3. conflict = another fact shares the gold line's "subject+relation" prefix
     (i.e. the same slot was given a different value earlier).
Questions whose answer is not verbatim in the context are skipped (counted).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..text import tokenize
from ..types import Example, MemoryUnit
from .base import register

_NUM = re.compile(r"^\s*(\d+)\.\s*(.*)$")
_DATA = Path(__file__).resolve().parents[2] / "data" / "mab_raw"

# module-level so we can print the skip count once after a load
LAST_STATS: dict = {}


def _parse_facts(context: str) -> list[tuple[int, str]]:
    facts = []
    for line in context.split("\n"):
        match = _NUM.match(line)
        if match:
            facts.append((int(match.group(1)), match.group(2).strip()))
    return facts


def _overlap(a: str, b: str) -> int:
    return len(set(tokenize(a)) & set(tokenize(b)))


def _load(variant: str) -> list[Example]:
    path = _DATA / f"conflict_{variant}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found — run `python3 eval/fetch_mab.py {variant}` first")
    raw = json.loads(path.read_text(encoding="utf-8"))
    facts = _parse_facts(raw["context"])
    # units are shared across all questions of this row (one big pool)
    units = [MemoryUnit(id=f"f{idx}", text=text, session_id="mab", ts=idx)
             for idx, text in facts]
    by_idx = {idx: text for idx, text in facts}

    examples: list[Example] = []
    skipped = 0
    n_conflict = 0
    for question_idx, (question, answer_list) in enumerate(zip(raw["questions"], raw["answers"])):
        answer = answer_list[0] if answer_list else ""
        candidates = [(idx, txt) for idx, txt in facts if answer and answer in txt]
        if not candidates:
            skipped += 1
            continue
        # pick evidence line: max question-overlap, tie -> latest index
        gold_idx, gold_txt = max(candidates,
                                 key=lambda cand: (_overlap(question, cand[1]), cand[0]))
        # conflict? another fact shares the "prefix before the answer"
        prefix = gold_txt.split(answer)[0].strip()
        same_slot = [idx for idx, txt in facts
                     if prefix and txt.strip().startswith(prefix)]
        category = "conflict" if len(same_slot) >= 2 else "stable"
        if category == "conflict":
            n_conflict += 1
        examples.append(Example(
            id=f"{variant}-q{question_idx}",
            units=units,                     # shared pool (retrieve over all facts)
            query=question,
            gold_unit_ids=[f"f{gold_idx}"],
            gold_answer=answer,
            category=category,
            meta={"same_slot": same_slot},
        ))
    LAST_STATS.clear()
    LAST_STATS.update(variant=variant, n_facts=len(facts), n_questions=len(raw["questions"]),
                      kept=len(examples), skipped=skipped, conflict=n_conflict,
                      stable=len(examples) - n_conflict)
    return examples


@register("mab_fact_sh_6k")
def mab_fact_sh_6k() -> list[Example]:
    return _load("sh_6k")


@register("mab_fact_sh_32k")
def mab_fact_sh_32k() -> list[Example]:
    return _load("sh_32k")


@register("mab_fact_sh_64k")
def mab_fact_sh_64k() -> list[Example]:
    return _load("sh_64k")


@register("mab_fact_sh_262k")
def mab_fact_sh_262k() -> list[Example]:
    return _load("sh_262k")


# --- multi-hop (mh_*): gold de CADEIA por backward chaining sobre linhas cruas ---

def _load_mh(variant: str) -> list[Example]:
    """Como _load, mas o gold é a cadeia completa (todos os hops), derivada
    judge-free pelos templates de mh_templates — NUNCA pelas triplas do LLM
    (senão o diagnóstico mede o extrator com ele mesmo). Perguntas cujo gold
    exige valor superseded (interferência de edits do gerador) são excluídas
    por regra mecânica e CONTADAS em LAST_STATS, nunca descartadas em silêncio."""
    from . import mh_templates as mt
    path = _DATA / f"conflict_{variant}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found — run `python3 eval/fetch_mab.py {variant}` first")
    raw = json.loads(path.read_text(encoding="utf-8"))
    facts = mt.parse_context(raw["context"])
    units = [MemoryUnit(id=f"f{f.idx}", text=f.text, session_id="mab", ts=f.idx)
             for f in facts]

    examples: list[Example] = []
    excluded: list[int] = []
    for question_idx, (question, answer_list) in enumerate(
            zip(raw["questions"], raw["answers"])):
        answer = answer_list[0] if answer_list else ""
        chain = mt.derive_gold_chain(facts, question, answer)
        if chain is None:
            excluded.append(question_idx)
            continue
        examples.append(Example(
            id=f"{variant}-q{question_idx}",
            units=units,                     # pool compartilhado
            query=question,
            gold_unit_ids=[f"f{f.idx}" for f in chain],
            gold_answer=answer,
            category=f"depth{len(chain)}",
            meta={"chain": [(f.subject, f.relation, f.obj, f.idx) for f in chain]},
        ))
    LAST_STATS.clear()
    LAST_STATS.update(variant=variant, n_facts=len(facts),
                      n_questions=len(raw["questions"]), kept=len(examples),
                      excluded_ids=excluded,
                      excluded_cause="gold exige valor superseded (edit-interference)")
    return examples


@register("mab_fact_mh_6k")
def mab_fact_mh_6k() -> list[Example]:
    return _load_mh("mh_6k")
