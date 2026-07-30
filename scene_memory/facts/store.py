"""The fact store: an append-only log of grounded statements.

The store object is a thin handle. Its log reference is REPLACED on each write,
never mutated in place, so a failure mid-write cannot leave a half-updated
store — the same discipline SceneMemory already follows.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from .extract import Candidate, Extractor
from .grounding import validate
from .projection import FactGroup, default_group_key, project, supersession_key
from .registry import RelationRegistry
from .types import Cardinality, Source, Statement, StructuredFacts, TextTurn

MAX_REJECTED = 1000


@dataclass(frozen=True)
class WriteResult:
    """What one write changed. This IS the per-turn audit record."""
    source_id: str
    at: datetime
    added: tuple[Statement, ...] = ()
    superseded: tuple[tuple[Statement, Statement], ...] = ()
    rejected: tuple[tuple[Candidate, str], ...] = ()


class FactStore:
    """One store per conversation."""

    def __init__(self, registry: RelationRegistry | None = None,
                 extractor: Extractor | None = None,
                 group_key: Callable[[Statement], str] = default_group_key) -> None:
        self._registry = registry or RelationRegistry()
        self._extractor = extractor
        self._group_key = group_key
        self._statements: tuple[Statement, ...] = ()
        self._writes: tuple[WriteResult, ...] = ()

    @property
    def statements(self) -> tuple[Statement, ...]:
        return self._statements

    @property
    def writes(self) -> tuple[WriteResult, ...]:
        return self._writes

    def groups(self) -> dict[str, FactGroup]:
        """The projection, recomputed from the log."""
        return project(self._statements, self._registry, self._group_key)

    def write(self, source: Source) -> WriteResult:
        if isinstance(source, StructuredFacts):
            accepted, rejected = list(source.statements), []
        else:
            accepted, rejected = self._extract(source)

        known = {statement.identity for statement in self._statements}
        fresh = tuple(s for s in accepted if s.identity not in known)
        superseded = self._superseded_by(fresh)

        result = WriteResult(source_id=source.id, at=source.at, added=fresh,
                             superseded=superseded,
                             rejected=tuple(rejected)[:MAX_REJECTED])
        self._statements = self._statements + fresh          # replaced, not mutated
        # The write log is NOT capped: one entry per write is already bounded by
        # the conversation, and truncating it would silently shorten changes().
        # MAX_REJECTED bounds only the rejected list, which a misbehaving
        # extractor could otherwise flood within a single write.
        self._writes = self._writes + (result,)
        return result

    def _extract(self, turn: TextTurn) -> tuple[list[Statement], list]:
        if self._extractor is None:
            raise ValueError("FactStore needs an extractor to write a TextTurn")
        accepted: list[Statement] = []
        rejected: list[tuple[Candidate, str]] = []
        for candidate in self._extractor.extract(turn):
            reason = validate(candidate, turn)
            if reason is not None:
                rejected.append((candidate, reason))
                continue
            accepted.append(Statement(
                subject=candidate.subject, relation=candidate.relation,
                object=candidate.object, speaker=turn.speaker, observed_at=turn.at,
                provenance=candidate.span, qualifiers=candidate.qualifiers,
                confidence=candidate.confidence,
                extractor=getattr(self._extractor, "name", "")))
        return accepted, rejected

    def _superseded_by(self, fresh: tuple[Statement, ...],
                       ) -> tuple[tuple[Statement, Statement], ...]:
        """Which existing statements each new FUNCTIONAL statement replaces.

        Threads `self._group_key` through every `supersession_key` call. The
        default parameter on `supersession_key` is `default_group_key` — relying
        on it here (by omitting the argument) would compute liveness on the raw
        subject even when this store was built with a coarser group_key, so a
        moved-from fact would silently fail to show up in `superseded` while
        `.groups()` (which does pass `self._group_key` through `project`)
        reports it as replaced. Same defect class as projection.py's
        `supersession_key`, which documents an earlier fix for the read path;
        this is the write-path half of the same invariant."""
        pairs: list[tuple[Statement, Statement]] = []
        for new in fresh:
            if self._registry.spec(new.relation).cardinality is Cardinality.CUMULATIVE:
                continue
            key = supersession_key(new, self._registry, self._group_key)
            for old in self._statements:
                if old.observed_at <= new.observed_at and \
                        supersession_key(old, self._registry, self._group_key) == key:
                    pairs.append((old, new))
        return tuple(pairs)
