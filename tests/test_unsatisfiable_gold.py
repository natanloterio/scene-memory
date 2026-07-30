"""Gold that rejects its own correct answer, and the predictions needed to see it.

Found 2026-07-30 while investigating why 235 of 422 held-out questions fail
under every arm. `substring_match_relaxed` splits gold on `or / ( ) ; ,` but NOT
on sentence boundaries, so a gold that states its answer in one sentence and
offers an alternative in the next collapses into a single alternative spanning
both:

    gold  '30 days. 31 days (including the last day) is also acceptable.'
    pred  '30 days'                                    -> REJECTED
    pred  'It was about 30 days between the two events' -> REJECTED
    pred  '30 days ago, 31 days. 30 days, 31 days.'     -> accepted

The only passing string is a dual hedge no well-behaved system would emit. 36
questions in `lme_heldout_s` are in this state and not one has ever been passed
by any arm — they were being reported as ordinary model failures.

Deliberately NARROW. The predicate requires an explicit acceptability marker
AND a rejected first sentence, because the obvious general version ("first
sentence is rejected") also flags:

  - `'Dr. Arati Prabhakar'`             — a title, not a sentence boundary
  - `'I attended three weddings. The couples were...'` — an ENUMERATION whose
    second sentence is required content, not an alternative phrasing

The second is the exact example `is_rubric_gold`'s docstring warns must stay
scoreable. Abstention gold (`'You did not mention this information. You
mentioned your cat Luna but not your hamster.'`) is likewise NOT flagged: the
full gold is hard to produce but genuinely producible, so removing it from the
denominator would hide a real capability gap.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.eval.e2e import (  # noqa: E402
    is_rubric_gold,
    is_unsatisfiable_gold,
    is_unscoreable_gold,
    substring_match_relaxed,
)

DUAL = "30 days. 31 days (including the last day) is also acceptable."
RANGE = "One week. Answers ranging from 7 days to 10 days are also acceptable."
ENUMERATION = ("I attended three weddings. The couples were Rachel and Mike, "
               "Emily and Sarah, and Jen and Chris.")
ABSTAIN = ("You did not mention this information. You mentioned your cat Luna "
           "but not your hamster.")


# --- the defect this predicate describes -------------------------------------

def test_the_matcher_rejects_the_golds_own_answer():
    """If this ever starts passing the matcher was fixed, and the predicate
    below should stop firing on its own."""
    assert substring_match_relaxed("30 days", DUAL) is False
    assert substring_match_relaxed("It was about 30 days between them", DUAL) is False


def test_only_the_dual_hedge_passes():
    assert substring_match_relaxed("30 days ago, 31 days. 30 days, 31 days.", DUAL) is True


def test_the_dual_hedge_still_requires_correct_arithmetic():
    """The item is unsatisfiable, not free — guessing does not pass it."""
    assert substring_match_relaxed("99 days ago, 100 days. 99 days, 100 days.", DUAL) is False


# --- what gets flagged -------------------------------------------------------

def test_dual_convention_gold_is_unsatisfiable():
    assert is_unsatisfiable_gold(DUAL) is True


def test_range_alternative_gold_is_unsatisfiable():
    assert is_unsatisfiable_gold(RANGE) is True


# --- what must NOT get flagged ----------------------------------------------

def test_enumeration_gold_stays_scoreable():
    """The second sentence is required content, not an alternative phrasing.
    Flagging this would hide a real failure — is_rubric_gold says so too."""
    assert is_unsatisfiable_gold(ENUMERATION) is False


def test_abstention_gold_stays_scoreable():
    """Hard to produce is not the same as impossible to produce."""
    assert is_unsatisfiable_gold(ABSTAIN) is False


def test_a_title_is_not_a_sentence_boundary():
    assert is_unsatisfiable_gold("Dr. Arati Prabhakar") is False


def test_short_gold_is_untouched():
    assert is_unsatisfiable_gold("blue") is False
    assert is_unsatisfiable_gold("") is False
    assert is_unsatisfiable_gold(None) is False


def test_an_acceptability_marker_alone_is_not_enough():
    """Both conditions are required. A gold carrying the marker across two
    sentences is still scoreable when a comma or 'or' already isolates the
    first answer, because then the matcher accepts it."""
    satisfiable = "7 days, or 8 days. 8 days is also acceptable."
    assert substring_match_relaxed("7 days", satisfiable) is True
    assert is_unsatisfiable_gold(satisfiable) is False


def test_a_second_sentence_alone_is_not_enough():
    """Without the marker the predicate stays out of the way, even when the
    matcher does reject the first sentence — that is the enumeration case."""
    assert substring_match_relaxed("I attended three weddings", ENUMERATION) is False
    assert is_unsatisfiable_gold(ENUMERATION) is False


def test_rubric_and_unsatisfiable_are_independent_predicates():
    assert is_rubric_gold(DUAL) is False
    assert is_unsatisfiable_gold(
        "The user would prefer detailed responses about video editing workflows "
        "with specific attention to advanced Premiere Pro settings and options.") is False


# --- the combined gate the evaluators use -----------------------------------

def test_unscoreable_covers_both_families():
    rubric = ("The user would prefer responses that suggest resources tailored "
              "to Adobe Premiere Pro and its advanced settings for video editing.")
    assert is_unscoreable_gold(rubric) is True
    assert is_unscoreable_gold(DUAL) is True
    assert is_unscoreable_gold(ENUMERATION) is False
    assert is_unscoreable_gold("blue") is False
