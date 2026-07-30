"""Writing facts, and the diff that comes back.

Goal 3 — inspecting how facts change across turns — is satisfied by the write
contract itself: every write reports what it added, what it replaced and what
it refused. There is no separate audit path to keep in sync.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import (  # noqa: E402
    Candidate,
    Cardinality,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)
from scene_memory.facts.registry import RelationRegistry, RelationSpec  # noqa: E402
from scene_memory.facts.store import FactStore  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
FUNCTIONAL = RelationRegistry().with_spec(
    "lives_in", RelationSpec(cardinality=Cardinality.FUNCTIONAL))


class StubExtractor:
    """Returns candidates per turn id. Keeps the store's tests model-free and
    lets a test script several turns without reaching into store internals."""
    name = "stub"

    def __init__(self, by_turn: dict[str, tuple[Candidate, ...]]):
        self._by_turn = by_turn

    def extract(self, turn: TextTurn) -> tuple[Candidate, ...]:
        return self._by_turn.get(turn.id, ())


def _turn(text: str, ident: str = "t1", minutes: int = 0) -> TextTurn:
    return TextTurn(id=ident, text=text, speaker="user", at=AT + timedelta(minutes=minutes))


def _lisbon_candidate(ident: str = "t1") -> Candidate:
    return Candidate(subject="user", relation="lives_in", object="Lisbon",
                     span=TextSpan(source_id=ident, start=10, end=16, text="Lisbon"))


def test_a_grounded_candidate_is_stored():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    result = store.write(_turn("I live in Lisbon"))
    assert [s.object for s in result.added] == ["Lisbon"]
    assert len(store.statements) == 1


def test_an_ungrounded_candidate_is_rejected_with_a_reason():
    bad = Candidate(subject="user", relation="lives_in", object="Porto",
                    span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (bad,)}))
    result = store.write(_turn("I live in Lisbon"))
    assert result.added == ()
    assert len(result.rejected) == 1
    assert "recoverable" in result.rejected[0][1]


def test_a_rejected_candidate_never_enters_the_log():
    bad = Candidate(subject="user", relation="lives_in", object="Porto",
                    span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (bad,)}))
    store.write(_turn("I live in Lisbon"))
    assert store.statements == ()


def test_the_statement_inherits_the_turns_speaker_and_time():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    statement = store.write(_turn("I live in Lisbon")).added[0]
    assert (statement.speaker, statement.observed_at) == ("user", AT)
    assert statement.extractor == "stub"


def test_writing_the_same_turn_twice_adds_nothing():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    store.write(_turn("I live in Lisbon"))
    second = store.write(_turn("I live in Lisbon"))
    assert second.added == ()
    assert len(store.statements) == 1


def test_a_functional_move_is_reported_as_a_supersession():
    extractor = StubExtractor({
        "t1": (_lisbon_candidate(),),
        "t2": (Candidate(subject="user", relation="lives_in", object="Porto",
                         span=TextSpan(source_id="t2", start=10, end=15, text="Porto")),),
    })
    store = FactStore(registry=FUNCTIONAL, extractor=extractor)
    store.write(_turn("I live in Lisbon"))
    result = store.write(_turn("I live in Porto", ident="t2", minutes=10))
    assert len(result.superseded) == 1
    old, new = result.superseded[0]
    assert (old.object, new.object) == ("Lisbon", "Porto")


def test_structured_facts_skip_extraction_and_span_validation():
    """A tool result has no prose to point at."""
    statement = Statement(
        subject="config.yaml", relation="sha256", object="abc123", speaker="tool",
        observed_at=AT,
        provenance=TextSpan(source_id="tool:read#3", start=0, end=6, text="abc123"))
    store = FactStore(registry=FUNCTIONAL)
    result = store.write(StructuredFacts(id="tool:read#3", statements=(statement,), at=AT))
    assert [s.object for s in result.added] == ["abc123"]


def test_writing_text_without_an_extractor_is_an_error():
    store = FactStore(registry=FUNCTIONAL)
    try:
        store.write(_turn("I live in Lisbon"))
    except ValueError as error:
        assert "extractor" in str(error)
    else:
        raise AssertionError("expected ValueError")


def test_every_write_is_recorded_for_inspection():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    store.write(_turn("I live in Lisbon"))
    assert len(store.writes) == 1
    assert store.writes[0].source_id == "t1"


def test_supersession_at_write_time_uses_the_stores_own_group_key():
    """Regression, not in the brief's Step 1 listing.

    The brief's own prose for supersession_key is explicit: "Always pass
    group_key through; omitting it silently reopens a Critical defect that
    cost two fix rounds" (see projection.py's `test_regrouping_also_changes_
    who_supersedes_whom` for the read-side version of this same defect). But
    the brief's own sample `_superseded_by` calls
    `supersession_key(new, self._registry)` and
    `supersession_key(old, self._registry)` with no third argument, so it
    falls back to `default_group_key` regardless of what `group_key` the store
    was constructed with. That means a store built with a custom group_key
    would compute supersession pairs inconsistently with what `.groups()`
    reports as superseded via `project()`, which DOES thread the store's
    group_key through correctly. This test fails against that sample code
    and passes once `_superseded_by` threads `self._group_key` through, as
    the brief's own text requires.
    """
    extractor = StubExtractor({
        "t1": (Candidate(subject="Alice", relation="lives_in", object="Lisbon",
                         span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon")),),
        "t2": (Candidate(subject="Bob", relation="lives_in", object="Porto",
                         span=TextSpan(source_id="t2", start=10, end=15, text="Porto")),),
    })
    store = FactStore(registry=FUNCTIONAL, extractor=extractor,
                      group_key=lambda s: s.relation.strip().lower())
    store.write(_turn("I live in Lisbon"))
    result = store.write(_turn("I live in Porto", ident="t2", minutes=10))
    assert len(result.superseded) == 1
    old, new = result.superseded[0]
    assert (old.object, new.object) == ("Lisbon", "Porto")
