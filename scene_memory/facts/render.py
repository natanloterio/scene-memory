"""Turning statements into prompt text that fits a budget.

Ranking is BM25 because it is the measured winner on this data: recall@5 0.966,
and the vector retriever lost by 0.469 recall@1. Do not replace it with
embeddings without a measurement.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

from ..text import tokenize
from .types import Statement

_K1 = 1.5
_B = 0.75


def render_statement(statement: Statement) -> str:
    """One compact line. Emits the extracted value only — never a
    matcher-inflated one; that is what cost the old pipeline its compression."""
    qualifiers = "".join(f" [{q.kind}: {q.value}]" for q in statement.qualifiers)
    return f"{statement.subject} {statement.relation}: {statement.object}{qualifiers}"


def estimate_tokens(text: str) -> int:
    """Whitespace word count. Deliberately dependency-free — hosts that care
    pass their model's real counter to `render_budgeted`."""
    return len(text.split())


def _document(statement: Statement) -> str:
    """What BM25 scores against — deliberately NOT what gets rendered.

    Includes the provenance span text, i.e. the source clause the fact came
    from. A terse `subject relation object` triple shares almost no vocabulary
    with a natural-language question ("where does the user live" vs
    "user lives_in Lisbon" overlap on `user` alone), so ranking on the triple
    alone is far weaker than the recall@5 0.966 that justified BM25 — that
    figure was measured over session PROSE. The source clause gives that prose
    back at zero token cost, because rendering still emits only the triple.

    FieldRef provenance (tool results) carries no span text, so those rank on
    the triple alone and will sit lower for conversational queries."""
    qualifiers = " ".join(q.value for q in statement.qualifiers)
    source = getattr(statement.provenance, "text", "")
    return (f"{statement.subject} {statement.relation} {statement.object} "
            f"{qualifiers} {source}")


def rank(statements: Sequence[Statement], query: str) -> list[Statement]:
    """BM25, highest first. Ties break on recency then confidence, so the order
    is total and the output is reproducible."""
    if not statements:
        return []
    docs = [tokenize(_document(s)) for s in statements]
    n = len(docs)
    avgdl = sum(len(doc) for doc in docs) / n if n else 0.0
    frequency: dict[str, int] = {}
    for doc in docs:
        for term in set(doc):
            frequency[term] = frequency.get(term, 0) + 1

    query_terms = tokenize(query)
    scored: list[tuple[float, int, Statement]] = []
    for index, (statement, doc) in enumerate(zip(statements, docs)):
        counts: dict[str, int] = {}
        for term in doc:
            counts[term] = counts.get(term, 0) + 1
        length = len(doc)
        score = 0.0
        for term in query_terms:
            if term not in counts:
                continue
            df = frequency[term]
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            tf = counts[term]
            denominator = tf + _K1 * (1 - _B + _B * length / avgdl) if avgdl else 1.0
            score += idf * (tf * (_K1 + 1)) / denominator
        scored.append((score, index, statement))

    scored.sort(key=lambda row: (-row[0],
                                 -row[2].observed_at.timestamp(),
                                 -row[2].confidence,
                                 row[1]))
    return [statement for _, _, statement in scored]


def render_budgeted(statements: Sequence[Statement], query: str, budget_tokens: int,
                    count_tokens: Callable[[str], int] = estimate_tokens,
                    ) -> tuple[str, tuple[Statement, ...], int, int]:
    """(text, kept, dropped, tokens). Never exceeds the budget; reports what
    did not fit rather than truncating silently.

    The cost is measured on the JOINED candidate, not as a sum of per-line
    costs. Those differ: the returned text separates lines with newlines, and a
    real tokenizer spends a token on each one. Summing per-line costs
    under-reports by the separator overhead and returns a string that busts the
    budget — silently, since the caller trusts `tokens <= budget_tokens` as
    proof the prompt fits. The default `estimate_tokens` hides this (newlines
    are free under a whitespace split), which is exactly why the bug survived
    its first test pass. Tokenizers are not additive in general:
    `count_tokens(a) + count_tokens(b) != count_tokens(a + "\n" + b)`."""
    if budget_tokens < 0:
        raise ValueError(f"budget_tokens must be >= 0, got {budget_tokens}")
    ordered = rank(statements, query)
    kept: list[Statement] = []
    lines: list[str] = []
    used = 0
    for statement in ordered:
        candidate = "\n".join(lines + [render_statement(statement)])
        cost = count_tokens(candidate)
        if cost > budget_tokens:
            continue          # a shorter later statement may still fit
        lines.append(render_statement(statement))
        kept.append(statement)
        used = cost
    return "\n".join(lines), tuple(kept), len(ordered) - len(kept), used
