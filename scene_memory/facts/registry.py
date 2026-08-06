"""Per-relation behaviour: does a newer value replace an older one?

The host owns this. An extractor may PROPOSE a cardinality; the registry
decides, because only the host knows its domain.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from .types import Cardinality


@dataclass(frozen=True)
class RelationSpec:
    """How one relation behaves.

    `identifying_qualifiers` names the qualifier kinds that make two FUNCTIONAL
    statements about different things: `salary_at` with {"place"} lets two
    employers coexist instead of overwriting each other."""
    cardinality: Cardinality = Cardinality.CUMULATIVE
    identifying_qualifiers: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        """Normalise at construction, not just at lookup: a spec registered
        with {"Place"} must still match a statement emitting kind="place",
        and vice versa — see projection.py's matching side of this fix."""
        object.__setattr__(self, "identifying_qualifiers", frozenset(
            kind.strip().lower() for kind in self.identifying_qualifiers))


DEFAULT_SPEC = RelationSpec()


def _key(relation: str) -> str:
    return relation.strip().lower()


_EMPTY: Mapping[str, RelationSpec] = MappingProxyType({})


@dataclass(frozen=True)
class RelationRegistry:
    """Immutable relation -> spec lookup. Unknown relations are CUMULATIVE.

    The default backing store is a MappingProxyType, not a dict: `frozen=True`
    stops `registry.specs = {}` but does NOT stop `registry.specs[k] = v`, so a
    plain dict default would leave every default-constructed registry mutable
    in place — and every lineage starts from one.

    It has to arrive through `default_factory`, not as a bare default: Python
    3.11 rejects any dataclass default whose `__hash__` is None, and
    mappingproxy's is. 3.12 and 3.13 accept it, which is why this never showed
    up locally — `requires-python = ">=3.11"` was a promise nothing checked
    until CI ran the suite on 3.11. The factory returns the same `_EMPTY`
    singleton, so nothing about the immutability argument above changes."""
    specs: Mapping[str, RelationSpec] = field(default_factory=lambda: _EMPTY)

    def spec(self, relation: str) -> RelationSpec:
        return self.specs.get(_key(relation), DEFAULT_SPEC)

    def with_spec(self, relation: str, spec: RelationSpec) -> RelationRegistry:
        """A NEW registry with `relation` registered; self is unchanged."""
        return RelationRegistry(MappingProxyType({**self.specs, _key(relation): spec}))
