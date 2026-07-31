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
from .render import estimate_tokens, render_budgeted
from .types import Source, Statement, StructuredFacts, TextTurn

# Cap is PER WRITE, not a lifetime total: each write's rejected list is capped
# independently, so a misbehaving extractor cannot flood one write's audit
# record without bound.
MAX_REJECTED = 1000


@dataclass(frozen=True)
class WriteResult:
    """What one write changed. This IS the per-turn audit record."""
    source_id: str
    at: datetime
    added: tuple[Statement, ...] = ()
    superseded: tuple[tuple[Statement, Statement], ...] = ()
    rejected: tuple[tuple[Candidate, str], ...] = ()
    rejected_dropped: int = 0


@dataclass(frozen=True)
class Recollection:
    """What recall put in front of the model, and what it could not fit."""
    text: str
    statements: tuple[Statement, ...]
    dropped: int
    tokens: int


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
        collected: list[Statement] = []
        for statement in accepted:
            if statement.identity in known:
                continue
            known.add(statement.identity)   # also dedupes WITHIN this write
            collected.append(statement)
        fresh = tuple(collected)

        before_live = self._live()
        extended = self._statements + fresh
        superseded = self._supersessions(before_live, extended, fresh)

        rejected = tuple(rejected)
        result = WriteResult(source_id=source.id, at=source.at, added=fresh,
                             superseded=superseded,
                             rejected=rejected[-MAX_REJECTED:],
                             rejected_dropped=max(0, len(rejected) - MAX_REJECTED))
        self._statements = extended                          # replaced, not mutated
        # The write log is NOT capped: one entry per write is already bounded by
        # the conversation, and truncating it would silently shorten changes().
        # MAX_REJECTED bounds only the rejected list, which a misbehaving
        # extractor could otherwise flood within a single write.
        self._writes = self._writes + (result,)
        return result

    def _recall(self, query: str, budget_tokens: int, *,
                count_tokens: Callable[[str], int] | None = None) -> Recollection:
        """Live facts ranked against the query, rendered up to the budget.

        Only CURRENT values are offered: a superseded address must never be
        presented as though it still held.

        PRIVATE. This is a retrieval, not an answer: no model runs here, and the
        caller gets ranked text it still has to read. Offering it beside
        `SceneMemory.answer` made the library present two things named like
        answers, one of which never answers anything. `SceneMemory.answer` is the
        single public read path."""
        text, kept, dropped, tokens = render_budgeted(
            self._live(), query, budget_tokens, count_tokens or estimate_tokens)
        return Recollection(text=text, statements=kept, dropped=dropped, tokens=tokens)

    def history(self, subject: str, relation: str) -> tuple[Statement, ...]:
        """Every value this slot has held, oldest first — superseded included.

        Locates the group by finding a MEMBER matching the request, not by
        comparing against `group.subject`/`group.relation`. Those are just
        `ordered[0]`'s fields — an arbitrary representative, whichever statement
        happened to be written first — so matching on them made the result
        depend on write order under a canonicalising `group_key`:

            group_key merges "user" and "the user"
            wrote "the user" first -> history("user") == ()      # false negative
            wrote "user" first     -> history("user") == both

        The whole group is returned by design: `group_key` is what defines
        identity here, so a host that canonicalises two spellings of one person
        gets both spellings' history, which is the point. The `subject`
        argument locates the group; it does not filter within it."""
        wanted = (subject.strip().lower(), relation.strip().lower())
        for group in self.groups().values():
            if any((statement.subject.strip().lower(),
                    statement.relation.strip().lower()) == wanted
                   for statement in group.statements):
                return group.statements
        return ()

    def changes(self, since: datetime) -> tuple[WriteResult, ...]:
        """Every write strictly after `since`."""
        return tuple(write for write in self._writes if write.at > since)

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

    def _live(self) -> tuple[Statement, ...]:
        """Statements that are current right now, in projection order."""
        return tuple(statement
                     for group in self.groups().values()
                     for statement in group.current)

    def _supersessions(self, before_live: tuple[Statement, ...],
                       extended: tuple[Statement, ...], fresh: tuple[Statement, ...],
                       ) -> tuple[tuple[Statement, Statement], ...]:
        """Pairs derived from the projection, not from ad-hoc comparison.

        `superseded` here means: the statement WAS live before this write and is
        not live after it, paired with the statement that now holds its
        supersession key. Deriving it from the projection is what keeps the
        write diff and `.groups()` from disagreeing — the earlier version
        compared each new statement against the whole append-only log and got
        both directions wrong. It re-reported statements that died in an
        EARLIER write (Lisbon appearing again two writes later, as though the
        newest value had replaced it directly), and it missed a replacement
        happening within a single write, because the two new statements were
        never compared against each other.

        Note the deliberate difference from `FactGroup.superseded`, which means
        simply "not current". A statement added and immediately outranked
        within the same write was never live, so it appears in `added` and in
        the group's `superseded`, but not in this write's pairs — nothing of
        it was ever replaced."""
        after = project(extended, self._registry, self._group_key)
        live_after = {id(statement)
                      for group in after.values() for statement in group.current}
        winner_by_key = {
            supersession_key(statement, self._registry, self._group_key): statement
            for group in after.values() for statement in group.current}
        fresh_ids = {id(statement) for statement in fresh}

        pairs: list[tuple[Statement, Statement]] = []
        for old in before_live:
            if id(old) in live_after:
                continue                    # still current, nothing replaced it
            winner = winner_by_key.get(
                supersession_key(old, self._registry, self._group_key))
            if winner is not None and id(winner) in fresh_ids:
                pairs.append((old, winner))
        return tuple(pairs)
