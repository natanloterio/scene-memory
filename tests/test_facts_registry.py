"""Which relations replace their value, and which accumulate.

Defaulting to CUMULATIVE is a safety choice: defaulting to FUNCTIONAL would
silently hide facts, and a memory that quietly drops a true fact is worse than
one that costs extra tokens.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Cardinality  # noqa: E402
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402


def test_an_unknown_relation_is_cumulative():
    """Never hide a fact you were not told to hide."""
    assert RelationRegistry().spec("visited").cardinality == Cardinality.CUMULATIVE


def test_a_relation_can_be_declared_functional():
    registry = RelationRegistry().with_spec(
        "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("lives_in").cardinality == Cardinality.FUNCTIONAL


def test_lookup_ignores_case_and_surrounding_space():
    registry = RelationRegistry().with_spec(
        "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("  LIVES_IN ").cardinality == Cardinality.FUNCTIONAL


def test_with_spec_returns_a_new_registry():
    """Immutability: registering must not mutate the caller's registry."""
    base = RelationRegistry()
    extended = base.with_spec("lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert base.spec("lives_in").cardinality == Cardinality.CUMULATIVE
    assert extended is not base


def test_a_default_registry_cannot_be_mutated_in_place():
    """frozen=True blocks rebinding the field, not mutating what it points to.
    Every registry lineage starts from RelationRegistry(), so a mutable default
    would leave the root of every chain writable."""
    import pytest
    with pytest.raises(TypeError):
        RelationRegistry().specs["lives_in"] = RelationSpec()


def test_registration_normalises_the_key_too():
    """Write-side normalisation, not just read-side. Without this a regression
    dropping _key() from with_spec would pass every other test here while
    silently making non-canonical registrations unfindable."""
    registry = RelationRegistry().with_spec(
        "  LIVES_IN ", RelationSpec(cardinality=Cardinality.FUNCTIONAL))
    assert registry.spec("lives_in").cardinality == Cardinality.FUNCTIONAL


def test_identifying_qualifiers_default_to_none():
    assert RelationSpec().identifying_qualifiers == frozenset()


def test_identifying_qualifiers_can_be_declared():
    """salary_at should not overwrite across employers."""
    spec = RelationSpec(cardinality=Cardinality.FUNCTIONAL,
                        identifying_qualifiers=frozenset({"place"}))
    registry = RelationRegistry().with_spec("salary_at", spec)
    assert registry.spec("salary_at").identifying_qualifiers == frozenset({"place"})


def test_identifying_qualifiers_are_normalised_at_construction():
    """A spec built with a capitalised or padded kind must still match a
    lowercase, trimmed kind on the statement side — normalise both ends."""
    spec = RelationSpec(identifying_qualifiers=frozenset({" Place "}))
    assert spec.identifying_qualifiers == frozenset({"place"})
