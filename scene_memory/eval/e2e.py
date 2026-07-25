"""End-to-end (answer-accuracy) evaluation — the real MAB-style metric.

Tests whether the READER produces the right answer, scored by
substring-exact-match (judge-free, MAB's Conflict-Resolution metric). Three
conditions isolate WHERE the failure lives:

- full      : reader sees ALL facts in order (full-context baseline).
- topk      : reader sees top-k retrieved facts, in retrieval-score order.
- topk_rec  : same top-k facts, but CHRONOLOGICAL order + "later overrides"
              instruction — i.e. the recency/validity signal handed to the
              reader (the "Correção 2" at read time).

If topk_rec >> topk on the conflict subset, the reader's failure was
not-knowing-which-fact-is-current, and surfacing recency fixes it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..retrieve.base import make as make_retriever
from ..types import Example, MemoryUnit

SYSTEM = ("You answer questions from a list of facts. Some facts were updated; "
          "when facts conflict, use the most recent one. Answer with ONLY the "
          "value, no explanation.")

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def _norm(s: str) -> str:
    return " ".join(_PUNCT.sub(" ", str(s).lower()).split())


def substring_match(pred: str, gold: str) -> bool:
    p, g = _norm(pred), _norm(gold)
    return bool(g) and g in p


def substring_match_relaxed(pred: str, gold: str) -> bool:
    """For free-form gold (LongMemEval): accept any answer alternative, matched at
    word boundaries. Gold like '25 minutes and 50 seconds (or 25:50)' splits into
    alternatives; a pred of '25:50' should count."""
    gold = str(gold)
    pn = f" {_norm(pred)} "
    alts = [gold] + re.split(r"\bor\b|/|\(|\)|;|,", gold)
    for a in alts:
        an = _norm(a)
        if an and f" {an} " in pn:
            return True
    return False


_NUMWORD = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
            "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
            "ten": "10", "eleven": "11", "twelve": "12"}


def _val_tokens(s: str) -> set[str]:
    # stem trailing plural 's' on longer tokens ("fridays"~"friday") and map
    # small number-words to digits ("four"~"4") — standard value normalizations.
    out = set()
    for t in _norm(s).split():
        t = t[:-1] if len(t) > 3 and t.endswith("s") else t
        out.add(_NUMWORD.get(t, t))
    return out


def obj_match(pred: str, gold: str) -> bool:
    """Fair match for a short EXTRACTED value against gold. Beyond the relaxed
    substring test: bidirectional token containment + numeric-core + plural stem,
    so '10-12' matches '10-12 hours' and 'fridays' matches 'Friday'. Guarded to
    SHORT gold (<=6 words) — a sentence-length gold uses the strict substring test
    so a stray shared number can't spuriously match."""
    if substring_match_relaxed(pred, gold):
        return True
    if len(str(gold).split()) > 6:
        return False
    po, go = _val_tokens(pred), _val_tokens(gold)
    if not po or not go:
        return False
    ng = {t for t in go if any(c.isdigit() for c in t)}
    if ng and ng <= po:                       # every number in gold appears in pred
        return True
    return go <= po or po <= go               # bidirectional containment


def _facts_block(units: list[MemoryUnit]) -> str:
    return "\n".join(f"- {u.text}" for u in units)


# connectors that separate a templated fact's "(subject, relation)" from its object
_CONN = (" the sport of ", " the city of ", " the country of ", " the continent of ",
         " of ", " to ", " for ", " is ", " in ", " by ", " with ")


def slot_key(text: str) -> str:
    """Prefix up to (and including) the last connector — i.e. the fact minus its
    object. Two facts about the same (subject, relation) share this key.
    A structural stand-in for entity+relation resolution (Stage 1 will do it
    properly); good enough for FactConsolidation's templated facts."""
    t = text.rstrip(".").strip()
    cut = max((t.rfind(c) + len(c) for c in _CONN if c in t), default=0)
    return t[:cut].strip().lower() if cut else t.lower()


def resolve_latest(units: list[MemoryUnit], slot_fn=None) -> list[MemoryUnit]:
    """Keep only the newest fact per slot (Zep-style invalidation at read time).

    slot_fn(unit) -> slot key. Defaults to the templated `slot_key(text)`; pass
    an LLM-triple slotter for the real resolver.
    """
    sf = slot_fn or (lambda u: slot_key(u.text))
    best: dict[str, MemoryUnit] = {}
    for u in units:
        key = sf(u) or slot_key(u.text)      # fall back to heuristic if resolver missed
        if key not in best or u.ts > best[key].ts:
            best[key] = u
    return sorted(best.values(), key=lambda u: u.ts)


def build_context(ex: Example, condition: str, k: int, retriever_name: str,
                  slot_fn=None) -> list[MemoryUnit]:
    if condition == "full":
        return list(ex.units)
    ranked = make_retriever(retriever_name).retrieve(ex.units, ex.query, k)
    by_id = {u.id: u for u in ex.units}
    chosen = [by_id[r.unit_id] for r in ranked]
    if condition == "topk_rec":
        chosen = sorted(chosen, key=lambda u: u.ts)                  # chronological
    elif condition == "topk_resolved":
        chosen = resolve_latest(chosen)                              # heuristic slot
    elif condition in ("topk_resolved_llm", "topk_resolved_scene"):
        chosen = resolve_latest(chosen, slot_fn=slot_fn)             # LLM / scene resolver
    return chosen


def prompt_for(ex: Example, units: list[MemoryUnit], condition: str) -> str:
    tail = ("\n(Facts are in chronological order; a later fact overrides an "
            "earlier one about the same thing.)") if condition == "topk_rec" else ""
    return f"Facts:\n{_facts_block(units)}{tail}\n\nQuestion: {ex.query}\nAnswer:"


@dataclass
class E2EResult:
    condition: str
    model: str
    k: int
    n: int
    by_category: dict
    overall: float


def evaluate_e2e(examples: list[Example], client, condition: str, k: int = 8,
                 retriever_name: str = "grep", limit: int | None = None,
                 progress: bool = False, slot_fn=None, matcher=None) -> E2EResult:
    match = matcher or substring_match
    rows = []
    exs = examples[:limit] if limit else examples
    for i, ex in enumerate(exs):
        units = build_context(ex, condition, k, retriever_name, slot_fn=slot_fn)
        pred = client.complete(SYSTEM, prompt_for(ex, units, condition))
        hit = match(pred, ex.gold_answer or "")
        rows.append((ex.category, hit))
        if progress and (i + 1) % 20 == 0:
            print(f"    {condition}: {i+1}/{len(exs)}")

    cats = sorted({c for c, _ in rows})
    by_cat = {c: sum(h for cc, h in rows if cc == c) / max(1, sum(1 for cc, _ in rows if cc == c))
              for c in cats}
    overall = sum(h for _, h in rows) / len(rows) if rows else 0.0
    return E2EResult(condition, getattr(client, "name", "?"), k, len(rows), by_cat, overall)
