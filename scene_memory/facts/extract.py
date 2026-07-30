"""The extractor boundary. Interface only — no extractor is implemented here.

Settling the schema before building an extractor is deliberate: training or
prompting against a lossy target bakes the loss in, and the older pipeline's
target was provably lossy. Any extractor satisfying this Protocol plugs in, and
the grounding contract makes them comparable — rejection rate is the first
model-independent quality signal this project has had.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .types import Cardinality, Qualifier, TextSpan, TextTurn


@dataclass(frozen=True)
class Candidate:
    """An extractor's proposal, before grounding has been checked."""
    subject: str
    relation: str
    object: str
    span: TextSpan | None = None
    qualifiers: tuple[Qualifier, ...] = ()
    proposed_cardinality: Cardinality | None = None
    confidence: float = 1.0


class Extractor(Protocol):
    """Turns one turn of prose into candidate facts."""
    name: str

    def extract(self, turn: TextTurn) -> tuple[Candidate, ...]:
        ...
