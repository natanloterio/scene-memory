"""The write-time gate: a fact must be recoverable from the source it cites.

Deliberately deterministic and model-free. A candidate that fails is REJECTED
rather than stored with a warning — leniency can be added later if measured
rejection rates prove impractical, but it cannot be taken back once callers
depend on it.

This module owns its own `normalize`. It must NOT import the eval matcher:
letting a scorer shape the store is the mistake this design exists to undo.
"""
from __future__ import annotations

import re

from .extract import Candidate
from .types import TextTurn

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return " ".join(_PUNCT.sub(" ", str(text).lower()).split())


def validate(candidate: Candidate, turn: TextTurn) -> str | None:
    """None when the candidate is grounded, else why it was rejected."""
    span = candidate.span
    if span is None:
        return "no span: a candidate extracted from text must cite one"
    if span.source_id != turn.id:
        return f"span source {span.source_id!r} does not match turn {turn.id!r}"
    if not 0 <= span.start < span.end <= len(turn.text):
        return f"span offsets {span.start}:{span.end} outside the source text"
    if turn.text[span.start:span.end] != span.text:
        return "span text does not match the source at those offsets"
    object_norm = normalize(candidate.object)
    if not object_norm:
        return "empty object"
    if object_norm not in normalize(span.text):
        return "object is not recoverable from its span"
    return None
