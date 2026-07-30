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


def _stmt(obj: str, minutes: int = 0, relation: str = "lives_in",
          source: str | None = None) -> Statement:
    """A ready-made Statement for StructuredFacts writes (no extraction)."""
    text = source or obj
    return Statement(
        subject="user", relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id=f"s{minutes}{text}", start=0,
                            end=len(text), text=text))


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


def test_excess_rejections_are_capped_and_the_loss_is_reported():
    """An audit record that discards evidence must say so."""
    from scene_memory.facts.store import MAX_REJECTED
    bad = tuple(
        Candidate(subject="user", relation="lives_in", object="Porto",
                  span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
        for _ in range(MAX_REJECTED + 5))
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": bad}))
    result = store.write(_turn("I live in Lisbon"))
    assert len(result.rejected) == MAX_REJECTED
    assert result.rejected_dropped == 5
    assert store.statements == ()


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


def test_a_statement_that_died_in_an_earlier_write_is_not_reported_again():
    """Regression. Comparing each new statement against the whole append-only
    log re-reported Lisbon two writes later, as though Faro had replaced it
    directly. Faro replaced Porto; Lisbon was already gone."""
    store = FactStore(registry=FUNCTIONAL)
    for index, (obj, minutes) in enumerate((("Lisbon", 0), ("Porto", 10), ("Faro", 20))):
        result = store.write(StructuredFacts(
            id=f"w{index}", statements=(_stmt(obj, minutes),), at=AT + timedelta(minutes=minutes)))
    assert [(old.object, new.object) for old, new in result.superseded] == [("Porto", "Faro")]


def test_a_replacement_inside_one_write_is_reported_against_what_was_live():
    """Two new values for one slot in a single write. What was live before is
    Lisbon, what is live after is Faro, so that is the pair. Porto was never
    live and so was never superseded — it appears in `added` only."""
    store = FactStore(registry=FUNCTIONAL)
    store.write(StructuredFacts(id="w0", statements=(_stmt("Lisbon", 0),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("Porto", 10), _stmt("Faro", 20)),
        at=AT + timedelta(minutes=20)))
    assert sorted(s.object for s in result.added) == ["Faro", "Porto"]
    assert [(old.object, new.object) for old, new in result.superseded] == [("Lisbon", "Faro")]
    assert [s.object for s in next(iter(store.groups().values())).current] == ["Faro"]


def test_the_write_diff_agrees_with_the_projection():
    """The invariant behind deriving pairs from the projection: anything the
    write says was superseded must actually be absent from current."""
    store = FactStore(registry=FUNCTIONAL)
    store.write(StructuredFacts(id="w0", statements=(_stmt("Lisbon", 0),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("Porto", 10),), at=AT + timedelta(minutes=10)))
    current = {id(s) for g in store.groups().values() for s in g.current}
    for old, _ in result.superseded:
        assert id(old) not in current


def test_duplicate_candidates_within_one_write_are_deduplicated():
    """Idempotency is by .identity, and the store is the trust boundary for it —
    a redundant extractor must not be able to double-write one fact."""
    store = FactStore(registry=FUNCTIONAL)
    duplicate = _stmt("Lisbon", 0)
    result = store.write(StructuredFacts(id="w0", statements=(duplicate, duplicate), at=AT))
    assert len(result.added) == 1
    assert len(store.statements) == 1


def test_corroboration_from_a_different_span_survives_the_store():
    """Same fact, different source: two statements, not one. Tested end to end
    through write(), not just at the Statement.identity level."""
    store = FactStore(registry=FUNCTIONAL)
    first = _stmt("Lisbon", 0, source="I live in Lisbon")
    second = _stmt("Lisbon", 0, source="Still living in Lisbon")
    result = store.write(StructuredFacts(id="w0", statements=(first, second), at=AT))
    assert len(result.added) == 2
    assert len(store.statements) == 2


def test_a_cumulative_relation_never_reports_a_supersession():
    """No test in this file exercised the CUMULATIVE branch through the store."""
    store = FactStore(registry=FUNCTIONAL)   # `visited` is unregistered -> cumulative
    store.write(StructuredFacts(
        id="w0", statements=(_stmt("MoMA", 0, relation="visited"),), at=AT))
    result = store.write(StructuredFacts(
        id="w1", statements=(_stmt("the Met", 10, relation="visited"),),
        at=AT + timedelta(minutes=10)))
    assert result.superseded == ()
    assert sorted(s.object for s in next(iter(store.groups().values())).current) == \
        ["MoMA", "the Met"]


def test_every_write_is_recorded_for_inspection():
    store = FactStore(registry=FUNCTIONAL, extractor=StubExtractor({"t1": (_lisbon_candidate(),)}))
    store.write(_turn("I live in Lisbon"))
    assert len(store.writes) == 1
    assert store.writes[0].source_id == "t1"


def test_supersession_at_write_time_uses_the_stores_own_group_key():
    """Regression from the previous fix round, kept here rather than dropped.

    The write-time supersession algorithm is now derived entirely from
    `project(...)` and `supersession_key(...)` calls that thread
    `self._group_key` through, so a store built with a non-default group_key
    computes the same liveness `.groups()` would report. This is the write-path
    half of the invariant `projection.py` documents on the read side
    (`test_regrouping_also_changes_who_supersedes_whom`)."""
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
