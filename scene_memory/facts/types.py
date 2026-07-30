"""The vocabulary of the fact store.

Three fields are required here that the older scene pipeline lacked or got
wrong, each for a measured reason (see the design doc):

- `provenance`: nothing recorded where a fact came from, so a wrong fact could
  not be traced or disproved.
- `speaker`: the frozen v4 extractor took USER facts only, and the 56
  single-session-assistant questions were the entire H1 deficit.
- `observed_at`: `datasets/lme.py` used the session's POSITION as its time,
  which disagrees with the clock on 133 of 422 items.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class TextSpan:
    """Where in a source text a value was found. `text` is denormalised so the
    span can be validated against the source and displayed without it."""
    source_id: str
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class FieldRef:
    """Provenance for structured input: a tool result has no prose to point at."""
    source_id: str
    path: str


Provenance = TextSpan | FieldRef


@dataclass(frozen=True)
class Qualifier:
    """A modifier a bare triple would discard — the time, place or participant.

    `value_repair.py` exists in the older pipeline solely to drag these back in
    after extraction dropped them. Here they are first-class instead."""
    kind: str
    value: str
    provenance: Provenance | None = None


class Cardinality(StrEnum):
    """Whether a newer value REPLACES an older one or joins it.

    `Slot.current` in the older scene layer was argmax(ts) for every relation:
    right for `lives_in`, false for `visited`, where two values are two events."""
    FUNCTIONAL = "functional"
    CUMULATIVE = "cumulative"


@dataclass(frozen=True)
class Statement:
    """One grounded fact. Immutable; supersession never edits or deletes it."""
    subject: str
    relation: str
    object: str
    speaker: str
    observed_at: datetime
    provenance: Provenance
    qualifiers: tuple[Qualifier, ...] = ()
    confidence: float = 1.0
    extractor: str = ""

    @property
    def identity(self) -> tuple[str, str, str, Provenance]:
        """Idempotency key. The SAME fact from the SAME place is one statement;
        the same fact from a different span is corroboration and is kept."""
        return (self.subject, self.relation, self.object, self.provenance)


@dataclass(frozen=True)
class TextTurn:
    """Prose to be extracted from — a conversation turn."""
    id: str
    text: str
    speaker: str
    at: datetime


@dataclass(frozen=True)
class StructuredFacts:
    """Statements the host already knows — a tool call's result. No extraction."""
    id: str
    statements: tuple[Statement, ...]
    at: datetime


Source = TextTurn | StructuredFacts
