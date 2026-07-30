"""Grounded fact store: facts that know where they came from.

Design: docs/superpowers/specs/2026-07-30-grounded-fact-store-design.md
"""
from .extract import Candidate, Extractor
from .grounding import normalize, validate
from .projection import default_group_key, FactGroup, project, supersession_key
from .registry import DEFAULT_SPEC, RelationRegistry, RelationSpec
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
    "Extractor",
    "FactGroup",
    "FieldRef",
    "normalize",
    "project",
    "Provenance",
    "Qualifier",
    "RelationRegistry",
    "RelationSpec",
    "Source",
    "Statement",
    "StructuredFacts",
    "supersession_key",
    "TextSpan",
    "TextTurn",
    "validate",
]
