"""The vocabulary of the fact store: what a fact is and where it came from."""
import sys
from dataclasses import FrozenInstanceError
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import (  # noqa: E402
    Candidate,
    Cardinality,
    FieldRef,
    Qualifier,
    Statement,
    StructuredFacts,
    TextSpan,
    TextTurn,
)

AT = datetime(2026, 7, 30, 12, 0, 0)


def _statement(**over) -> Statement:
    base = dict(
        subject="user", relation="lives_in", object="Lisbon", speaker="user",
        observed_at=AT,
        provenance=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"),
    )
    return Statement(**{**base, **over})


def test_a_statement_records_who_said_it_and_when():
    """speaker and observed_at are required: the frozen v4 extractor took USER
    facts only, and the loader's ts was a position rather than a time."""
    statement = _statement()
    assert statement.speaker == "user"
    assert statement.observed_at == AT


def test_a_statement_is_immutable():
    with pytest.raises(FrozenInstanceError):
        _statement().object = "Porto"


def test_provenance_can_be_a_text_span_or_a_field_ref():
    span = _statement()
    field = _statement(provenance=FieldRef(source_id="tool:read#3", path="result.path"))
    assert isinstance(span.provenance, TextSpan)
    assert isinstance(field.provenance, FieldRef)


def test_qualifiers_carry_the_modifiers_a_bare_triple_drops():
    """'I visited MoMA on Jan 8 with my sister' must not lose Jan 8 or sister."""
    statement = _statement(
        relation="visited", object="MoMA",
        qualifiers=(Qualifier(kind="time", value="2023-01-08"),
                    Qualifier(kind="participant", value="my sister")),
    )
    assert [q.kind for q in statement.qualifiers] == ["time", "participant"]


def test_identity_is_the_idempotency_key():
    """Same fact from the same place is the same statement."""
    assert _statement().identity == _statement().identity


def test_the_same_fact_from_a_different_span_is_a_distinct_statement():
    """Two assertions of one fact are corroboration, not duplication."""
    other = _statement(provenance=TextSpan(source_id="t2", start=0, end=6, text="Lisbon"))
    assert _statement().identity != other.identity


def test_cardinality_defaults_are_named():
    assert Cardinality.FUNCTIONAL == "functional"
    assert Cardinality.CUMULATIVE == "cumulative"


def test_a_candidate_is_a_statement_without_provenance_yet():
    candidate = Candidate(subject="user", relation="lives_in", object="Lisbon")
    assert candidate.span is None
    assert candidate.confidence == 1.0
    assert candidate.proposed_cardinality is None


def test_sources_carry_their_own_time_and_id():
    turn = TextTurn(id="t1", text="I live in Lisbon", speaker="user", at=AT)
    facts = StructuredFacts(id="tool:read#3", statements=(_statement(),), at=AT)
    assert (turn.id, turn.speaker) == ("t1", "user")
    assert facts.statements[0].object == "Lisbon"
