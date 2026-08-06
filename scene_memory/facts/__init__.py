"""Grounded fact store: facts that know where they came from.

Design: docs/superpowers/specs/2026-07-30-grounded-fact-store-design.md
(local, not versioned — see .gitignore; absent from a fresh clone.)
"""
from .extract import Candidate, Extractor
from .grounding import normalize, validate
from .projection import default_group_key, FactGroup, project, supersession_key
from .registry import DEFAULT_SPEC, RelationRegistry, RelationSpec
from .render import estimate_tokens, rank, render_budgeted, render_statement
from .store import FactStore, MAX_REJECTED, WriteResult
from .types import (
    Cardinality,
    FieldRef,
    Provenance,
    Qualifier,
    Source,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)

__all__ = [
    "Candidate",
    "Cardinality",
    "default_group_key",
    "DEFAULT_SPEC",
    "estimate_tokens",
    "Extractor",
    "FactGroup",
    "FactStore",
    "FieldRef",
    "MAX_REJECTED",
    "normalize",
    "project",
    "Provenance",
    "Qualifier",
    "rank",
    "RelationRegistry",
    "RelationSpec",
    "render_budgeted",
    "render_statement",
    "Source",
    "Statement",
    "StructuredFacts",
    "supersession_key",
    "TextSpan",
    "TextTurn",
    "validate",
    "WriteResult",
]
