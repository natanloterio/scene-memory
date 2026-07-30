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
from dataclasses import dataclass, field

from ..retrieve.base import make as make_retriever
from ..types import Example, MemoryUnit

SYSTEM = ("You answer questions from a list of facts. Some facts were updated; "
          "when facts conflict, use the most recent one. Answer with ONLY the "
          "value, no explanation.")

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def _norm(text: str) -> str:
    return " ".join(_PUNCT.sub(" ", str(text).lower()).split())


def substring_match(pred: str, gold: str) -> bool:
    pred_norm, gold_norm = _norm(pred), _norm(gold)
    return bool(gold_norm) and gold_norm in pred_norm


_RUBRIC_MAX_WORDS = 15
# A rubric describes the PROPERTIES a good answer should have, rather than
# stating a fact. On LongMemEval this phrasing selects exactly the 30
# single-session-preference golds and nothing else in lme_heldout_s/lme_ku_s.
_RUBRIC_MARKERS = ("would prefer",)


def is_rubric_gold(gold, max_words: int = _RUBRIC_MAX_WORDS) -> bool:
    """True when gold is an LLM-judge rubric that substring matching can never
    satisfy — e.g. "The user would prefer responses that suggest resources
    tailored to Adobe Premiere Pro...". LongMemEval's 30
    `single-session-preference` golds are all of this shape (median 58 words);
    every one scores 0 whatever the model does, so reporting them as ordinary
    misses attributes a measurement artifact to the model.

    Length alone is NOT sufficient and must not be used on its own: long
    ENUMERATION golds ("I attended three weddings. The couples were...") and
    gold-abstain golds ("You did not mention this information...") are real,
    checkable answers — flagging those would hide true failures. Both
    conditions are required."""
    text = "" if gold is None else str(gold)
    if len(text.split()) <= max_words:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in _RUBRIC_MARKERS)


def substring_match_relaxed(pred: str, gold: str) -> bool:
    """For free-form gold (LongMemEval): accept any answer alternative, matched at
    word boundaries. Gold like '25 minutes and 50 seconds (or 25:50)' splits into
    alternatives; a pred of '25:50' should count.

    Note the split set is `or / ( ) ; ,` — NOT the sentence boundary. Gold that
    offers its alternative in a SECOND SENTENCE therefore collapses into one
    alternative spanning both; `is_unsatisfiable_gold` detects that case rather
    than changing this matcher, so published numbers stay comparable."""
    gold = str(gold)
    pred_norm = f" {_norm(pred)} "
    alts = [gold] + re.split(r"\bor\b|/|\(|\)|;|,", gold)
    for alt in alts:
        alt_norm = _norm(alt)
        if alt_norm and f" {alt_norm} " in pred_norm:
            return True
    return False


# A later sentence that explicitly sanctions an ALTERNATIVE answer. Distinct
# from a later sentence carrying required content (an enumeration's detail).
_ALTERNATIVE_MARKERS = ("is also acceptable", "are also acceptable")
# Sentence boundary: a period after a word character, not after a bare digit
# run ('28. Kg3' is a move number) and not mid-abbreviation ('Dr. Prabhakar'
# survives because the predicate also requires an alternative marker).
_SENTENCE_SPLIT = re.compile(r"(?<=[^\W\d_])\.\s+")


def is_unsatisfiable_gold(gold) -> bool:
    """True when no correct answer can satisfy this gold under the frozen
    matcher — the gold states an answer, then sanctions an alternative in a
    later sentence, and `substring_match_relaxed` accepts neither alone:

        gold  '30 days. 31 days (including the last day) is also acceptable.'
        pred  '30 days'  -> rejected, though the gold calls it correct

    The only accepted string is '30 days 31 days' contiguous — a dual hedge no
    well-behaved system emits. On `lme_heldout_s` this selects 36 questions
    (34 temporal-reasoning, 2 multi-session); none has ever been passed by any
    arm, and all were being reported as ordinary model failures.

    BOTH conditions are required and neither is sufficient:

    - An acceptability marker alone would flag gold the matcher already
      handles ('7 days is also acceptable.' passes on pred '7 days').
    - A rejected first sentence alone would flag ENUMERATION gold ('I attended
      three weddings. The couples were...'), whose second sentence is required
      content, not an alternative phrasing — `is_rubric_gold` warns about
      exactly that gold. It would also flag abstention gold, which is hard to
      produce but genuinely producible, and titles like 'Dr. Arati Prabhakar'.

    Self-disarming: if the matcher is ever taught to split on sentences, the
    first sentence starts matching and this returns False on its own."""
    text = "" if gold is None else str(gold).strip()
    if not any(marker in text.lower() for marker in _ALTERNATIVE_MARKERS):
        return False
    sentences = [part.strip() for part in _SENTENCE_SPLIT.split(text) if part.strip()]
    if len(sentences) < 2:
        return False
    return not substring_match_relaxed(sentences[0], text)


def is_unscoreable_gold(gold) -> bool:
    """Gold that substring matching cannot score, for either known reason: an
    LLM-judge rubric (`is_rubric_gold`) or a gold that rejects its own answer
    (`is_unsatisfiable_gold`). The evaluators gate on this; the two predicates
    stay separate so each can be tested and reported on its own."""
    return is_rubric_gold(gold) or is_unsatisfiable_gold(gold)


_NUMWORD = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
            "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
            "ten": "10", "eleven": "11", "twelve": "12"}


def _val_tokens(text: str) -> set[str]:
    # stem trailing plural 's' on longer tokens ("fridays"~"friday") and map
    # small number-words to digits ("four"~"4") — standard value normalizations.
    out = set()
    for token in _norm(text).split():
        token = token[:-1] if len(token) > 3 and token.endswith("s") else token
        out.add(_NUMWORD.get(token, token))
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
    pred_tokens, gold_tokens = _val_tokens(pred), _val_tokens(gold)
    if not pred_tokens or not gold_tokens:
        return False
    gold_numbers = {token for token in gold_tokens
                    if any(char.isdigit() for char in token)}
    if gold_numbers and gold_numbers <= pred_tokens:  # every number in gold appears in pred
        return True
    return gold_tokens <= pred_tokens or pred_tokens <= gold_tokens  # bidirectional containment


def _facts_block(units: list[MemoryUnit]) -> str:
    return "\n".join(f"- {unit.text}" for unit in units)


# connectors that separate a templated fact's "(subject, relation)" from its object
_CONN = (" the sport of ", " the city of ", " the country of ", " the continent of ",
         " of ", " to ", " for ", " is ", " in ", " by ", " with ")


def slot_key(text: str) -> str:
    """Prefix up to (and including) the last connector — i.e. the fact minus its
    object. Two facts about the same (subject, relation) share this key.
    A structural stand-in for entity+relation resolution (Stage 1 will do it
    properly); good enough for FactConsolidation's templated facts."""
    trimmed = text.rstrip(".").strip()
    cut = max((trimmed.rfind(conn) + len(conn) for conn in _CONN if conn in trimmed),
              default=0)
    return trimmed[:cut].strip().lower() if cut else trimmed.lower()


def resolve_latest(units: list[MemoryUnit], slot_fn=None) -> list[MemoryUnit]:
    """Keep only the newest fact per slot (Zep-style invalidation at read time).

    slot_fn(unit) -> slot key. Defaults to the templated `slot_key(text)`; pass
    an LLM-triple slotter for the real resolver.
    """
    slot_key_fn = slot_fn or (lambda unit: slot_key(unit.text))
    best: dict[str, MemoryUnit] = {}
    for unit in units:
        key = slot_key_fn(unit) or slot_key(unit.text)  # fall back to heuristic if resolver missed
        if key not in best or unit.ts > best[key].ts:
            best[key] = unit
    return sorted(best.values(), key=lambda unit: unit.ts)


def build_context(ex: Example, condition: str, k: int, retriever_name: str,
                  slot_fn=None) -> list[MemoryUnit]:
    if condition == "full":
        return list(ex.units)
    ranked = make_retriever(retriever_name).retrieve(ex.units, ex.query, k)
    by_id = {unit.id: unit for unit in ex.units}
    chosen = [by_id[result.unit_id] for result in ranked]
    if condition == "topk_rec":
        chosen = sorted(chosen, key=lambda unit: unit.ts)            # chronological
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
class E2ERow:
    """One question. Paired comparisons (and therefore the prereg's CI90 on a
    paired difference) need these rows — aggregates alone cannot produce one.

    A dataclass, not a NamedTuple, so `asdict` gives the `--out` JSON named
    fields instead of a positional array."""
    id: str
    category: str
    hit: bool
    unscoreable: bool
    pred: str = ""          # what was actually answered; without it a failed
                            # row cannot be diagnosed without a full re-run


@dataclass
class E2EResult:
    condition: str
    model: str
    k: int
    n: int
    by_category: dict
    overall: float                  # unchanged basis: unscoreable count as misses
    retriever: str = ""             # which retriever built the context (H1 confound)
    per_example: list[E2ERow] = field(default_factory=list)
    n_unscoreable: int = 0          # gold a substring matcher cannot score
    acc_scoreable: float = 0.0      # accuracy over the scoreable subset only


def evaluate_e2e(examples: list[Example], client, condition: str, k: int = 8,
                 retriever_name: str = "bm25", limit: int | None = None,
                 progress: bool = False, slot_fn=None, matcher=None) -> E2EResult:
    """`retriever_name` defaults to bm25 to match `scene-read`. It used to
    default to grep, which silently gave the two H1 arms different retrieval
    quality (recall@5 0.882 vs 0.960) — the comparison was confounded."""
    match = matcher or substring_match
    rows: list[E2ERow] = []
    selected = examples[:limit] if limit else examples
    for index, example in enumerate(selected):
        units = build_context(example, condition, k, retriever_name, slot_fn=slot_fn)
        pred = client.complete(SYSTEM, prompt_for(example, units, condition))
        gold = example.gold_answer or ""
        rows.append(E2ERow(id=example.id, category=example.category,
                           hit=match(pred, gold), unscoreable=is_unscoreable_gold(gold),
                           pred=str(pred)))
        if progress and (index + 1) % 20 == 0:
            print(f"    {condition}: {index+1}/{len(selected)}")

    categories = sorted({row.category for row in rows})
    by_cat = {category:
              sum(row.hit for row in rows if row.category == category)
              / max(1, sum(1 for row in rows if row.category == category))
              for category in categories}
    overall = sum(row.hit for row in rows) / len(rows) if rows else 0.0
    scoreable = [row for row in rows if not row.unscoreable]
    return E2EResult(condition, getattr(client, "name", "?"), k, len(rows), by_cat,
                     overall, retriever=retriever_name, per_example=rows,
                     n_unscoreable=len(rows) - len(scoreable),
                     acc_scoreable=(sum(row.hit for row in scoreable) / len(scoreable)
                                    if scoreable else 0.0))
