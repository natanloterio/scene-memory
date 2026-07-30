"""The derived view over the statement log.

Recomputed, never maintained. Grouping is a plugged-in function, so revising
canonicalisation costs a regroup rather than a re-extraction — which matters:
canonicalisation is imperfect but not critical, and re-extraction is slow and
cache-unsafe.

Deliberately does NOT import scene_memory.scene.canon. A host that wants that
canonicaliser passes it as `group_key`; the store stays dependency-free.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Sequence

from .registry import RelationRegistry
from .types import Cardinality, Statement


def default_group_key(statement: Statement) -> str:
    """Case- and space-insensitive (subject, relation). Intentionally naive —
    swap it out rather than growing it."""
    return f"{statement.subject.strip().lower()}|{statement.relation.strip().lower()}"


def supersession_key(statement: Statement, registry: RelationRegistry,
                     group_key: Callable[[Statement], str] = default_group_key,
                     ) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    """What two statements must share for the newer to replace the older.

    Takes the SAME `group_key` the projection was built with. Hardcoding
    `default_group_key` here would mean a host that plugs in a canonicaliser
    gets its statements merged for display while liveness is still computed on
    the raw subject string — every superseded value would report as current.
    That is silent corruption, and it would falsify the whole reason this is a
    recomputed projection.

    Qualifiers key on (kind, value) pairs, not bare values: keying on values
    alone lets `place=Acme, role=Manager` collide with `place=Manager,
    role=Acme`, so two genuinely different facts supersede each other."""
    spec = registry.spec(statement.relation)
    identifying = tuple(sorted(
        (qualifier.kind.strip().lower(), qualifier.value.strip().lower())
        for qualifier in statement.qualifiers
        if qualifier.kind.strip().lower() in spec.identifying_qualifiers))
    # The relation is ALWAYS part of the key, independent of grouping. Cardinality
    # is looked up per relation, so a bucket spanning two relations is incoherent:
    # under a group_key coarser than (subject, relation) — one that drops the
    # relation — a FUNCTIONAL `works_as` would otherwise evict a FUNCTIONAL
    # `lives_in`, silently losing a live fact. Verified before this was added.
    return (group_key(statement), statement.relation.strip().lower(), identifying)


@dataclass(frozen=True)
class FactGroup:
    """Everything known about one (subject, relation)."""
    key: str
    subject: str
    relation: str
    statements: tuple[Statement, ...]     # chronological, all of them
    current: tuple[Statement, ...]        # still live
    superseded: tuple[Statement, ...]     # replaced, kept not deleted


def project(statements: Sequence[Statement], registry: RelationRegistry,
            group_key: Callable[[Statement], str] = default_group_key,
            ) -> dict[str, FactGroup]:
    """Group the log and split each group into live and superseded values."""
    buckets: dict[str, list[Statement]] = defaultdict(list)
    for statement in statements:
        buckets[group_key(statement)].append(statement)

    groups: dict[str, FactGroup] = {}
    for key, bucket in buckets.items():
        ordered = tuple(sorted(bucket, key=lambda s: s.observed_at))
        current, superseded = _split(ordered, registry, group_key)
        first = ordered[0]
        groups[key] = FactGroup(key=key, subject=first.subject,
                                relation=first.relation, statements=ordered,
                                current=current, superseded=superseded)
    return groups


def _split(ordered: tuple[Statement, ...], registry: RelationRegistry,
           group_key: Callable[[Statement], str] = default_group_key,
           ) -> tuple[tuple[Statement, ...], tuple[Statement, ...]]:
    """Newest wins per supersession key, but only for FUNCTIONAL relations.

    On an exact `observed_at` tie the LAST statement in input order wins, since
    `sorted` is stable and a later assignment overwrites an earlier one. For a
    log-backed store that means last-written-wins, which is the intended rule."""
    winners: dict[tuple[str, str, tuple[tuple[str, str], ...]], Statement] = {}
    cumulative: list[Statement] = []
    for statement in ordered:
        if registry.spec(statement.relation).cardinality is Cardinality.CUMULATIVE:
            cumulative.append(statement)
            continue
        winners[supersession_key(statement, registry, group_key)] = statement  # later overwrites
    # Identity, not equality: two statements can compare equal as frozen
    # dataclasses while being distinct assertions from different sources.
    live = {id(s) for s in winners.values()} | {id(s) for s in cumulative}
    current = tuple(s for s in ordered if id(s) in live)
    superseded = tuple(s for s in ordered if id(s) not in live)
    return current, superseded
