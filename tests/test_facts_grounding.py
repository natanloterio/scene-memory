"""A fact must prove it came from where it says it did.

This is the store's only defence against a hallucinated fact, and it is
deterministic — no model in the loop. It is also what makes extractors
comparable: rejection rate is a model-independent quality metric.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Candidate, TextSpan, TextTurn  # noqa: E402
from scene_memory.facts.grounding import normalize, validate  # noqa: E402

AT = datetime(2026, 7, 30, 12, 0, 0)
TURN = TextTurn(id="t1", text="I live in Lisbon and work as an engineer",
                speaker="user", at=AT)


def _candidate(**over) -> Candidate:
    base = dict(subject="user", relation="lives_in", object="Lisbon",
                span=TextSpan(source_id="t1", start=10, end=16, text="Lisbon"))
    return Candidate(**{**base, **over})


def test_a_grounded_candidate_is_accepted():
    assert validate(_candidate(), TURN) is None


def test_a_candidate_without_a_span_is_rejected():
    assert "span" in validate(_candidate(span=None), TURN)


def test_offsets_outside_the_source_are_rejected():
    bad = TextSpan(source_id="t1", start=100, end=200, text="Lisbon")
    assert "outside" in validate(_candidate(span=bad), TURN)


def test_span_text_that_disagrees_with_the_source_is_rejected():
    """Off-by-one offsets are the common extractor bug and must not slip through."""
    bad = TextSpan(source_id="t1", start=9, end=15, text="Lisbon")
    assert "does not match" in validate(_candidate(span=bad), TURN)


def test_a_span_from_another_source_is_rejected():
    bad = TextSpan(source_id="t2", start=10, end=16, text="Lisbon")
    assert "source" in validate(_candidate(span=bad), TURN)


def test_an_object_absent_from_its_span_is_rejected():
    """The hallucination case: the span is real, the value is invented."""
    assert "recoverable" in validate(_candidate(object="Porto"), TURN)


def test_an_empty_object_is_rejected():
    """normalize('') is a substring of everything; guard it explicitly."""
    assert "empty" in validate(_candidate(object="   "), TURN)


def test_the_object_may_be_a_normalised_form_of_the_span():
    """Case and punctuation differences are not hallucinations."""
    span = TextSpan(source_id="t1", start=10, end=16, text="Lisbon")
    assert validate(_candidate(object="lisbon", span=span), TURN) is None


def test_normalize_lowercases_and_strips_punctuation():
    assert normalize("  Lisbon, Portugal!  ") == "lisbon portugal"


def test_a_value_that_only_matches_across_word_boundaries_is_rejected():
    """Regression: raw substring matching grounded 'gin' in 'engineer'.

    This is the hallucination class the module exists to catch, and the one
    most likely to appear in practice — a truncated or partial value that still
    lands inside the span's letters."""
    turn = TextTurn(id="t1", text="I work as an engineer", speaker="user", at=AT)
    span = TextSpan(source_id="t1", start=13, end=21, text="engineer")
    for hallucinated in ("gin", "nee", "e", "ginee"):
        candidate = _candidate(object=hallucinated, span=span)
        assert validate(candidate, turn) == "object is not recoverable from its span", \
            f"{hallucinated!r} must not ground against 'engineer'"


def test_a_multi_word_object_still_grounds():
    """The fix must not break legitimate multi-word values."""
    turn = TextTurn(id="t1", text="I work as an engineer", speaker="user", at=AT)
    span = TextSpan(source_id="t1", start=10, end=21, text="an engineer")
    assert validate(_candidate(object="an engineer", span=span), turn) is None
