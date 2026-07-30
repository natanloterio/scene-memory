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
    in place — and every lineage starts from one."""
    specs: Mapping[str, RelationSpec] = _EMPTY

    def spec(self, relation: str) -> RelationSpec:
        return self.specs.get(_key(relation), DEFAULT_SPEC)

    def with_spec(self, relation: str, spec: RelationSpec) -> RelationRegistry:
        """A NEW registry with `relation` registered; self is unchanged."""
        return RelationRegistry(MappingProxyType({**self.specs, _key(relation): spec}))
