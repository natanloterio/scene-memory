"""Instrumentation the held-out run needed and did not have.

Three gaps found by the 2026-07-29 pre-registered run (results/real_benchmarks):

1. Only aggregates were emitted, so H1's pre-registered criterion (the CI90
   lower bound of a PAIRED difference) could not be computed at all.
2. `e2e` defaulted to `--retriever grep` while `scene-read` defaulted to
   `bm25`, so the two H1 arms silently ran on different retrieval quality
   (recall@5 0.882 vs 0.960) and the comparison was confounded.
3. `single-session-preference` gold is a ~58-word rubric, which substring
   matching can never satisfy — those 30 questions scored ~0 regardless of
   model quality and were reported as ordinary failures.

Every field added here is additive: `overall`/`acc` keep their old meaning so
previously published numbers stay reproducible.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.types import Example, MemoryUnit  # noqa: E402

RUBRIC = ("The user would prefer responses that suggest resources specifically "
          "tailored to Adobe Premiere Pro, especially those that delve into its "
          "advanced settings and workflow optimizations for video editing.")


class EchoClient:
    """Answers with a fixed string, so hits are decided by the matcher alone."""
    name = "echo"

    def __init__(self, reply: str):
        self.reply = reply

    def complete(self, system: str, user: str) -> str:
        return self.reply


def _examples() -> list[Example]:
    units = [MemoryUnit(id="u1", text="the sky is blue", ts=1),
             MemoryUnit(id="u2", text="the grass is green", ts=2)]
    return [
        Example(id="q1", units=units, query="what colour is the sky",
                gold_unit_ids=["u1"], gold_answer="blue", category="colour"),
        Example(id="q2", units=units, query="what colour is the grass",
                gold_unit_ids=["u2"], gold_answer="green", category="colour"),
    ]


# --- 1. per-example rows -----------------------------------------------------

def test_e2e_emits_one_row_per_example_with_id_and_hit():
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")

    assert [row.id for row in result.per_example] == ["q1", "q2"]
    assert [row.hit for row in result.per_example] == [True, False]
    assert [row.category for row in result.per_example] == ["colour", "colour"]


def test_scene_reader_emits_one_row_per_example_with_id_and_hit():
    from scene_memory.eval.sq_reader import eval_scene_reader

    result = eval_scene_reader(_examples(), EchoClient(""), EchoClient("blue"),
                               retriever_name="bm25", k=2, progress=False)

    assert [row.id for row in result.per_example] == ["q1", "q2"]
    assert [row.hit for row in result.per_example] == [True, False]


def test_per_example_rows_reproduce_the_aggregate():
    """The headline number must be derivable from the rows, or the rows are
    describing a different run than the one that was published."""
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")

    hits = sum(row.hit for row in result.per_example)
    assert result.overall == hits / len(result.per_example)


# --- 2. the retriever confound ----------------------------------------------

def test_e2e_records_which_retriever_produced_the_context():
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="grep")

    assert result.retriever == "grep"


def test_scene_reader_records_which_retriever_produced_the_context():
    from scene_memory.eval.sq_reader import eval_scene_reader

    result = eval_scene_reader(_examples(), EchoClient(""), EchoClient("blue"),
                               retriever_name="bm25", k=2, progress=False)

    assert result.retriever == "bm25"


def test_e2e_cli_default_retriever_matches_scene_read():
    """H1 compares these two arms directly; different defaults confound it."""
    import argparse

    from scene_memory.commands.e2e import add_e2e_parser
    from scene_memory.commands.scene_read import add_scene_read_parser

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    add_e2e_parser(sub)
    add_scene_read_parser(sub)

    e2e_default = parser.parse_args(["e2e"]).retriever
    read_default = parser.parse_args(["scene-read"]).retriever
    assert e2e_default == read_default


# --- 3. gold that substring matching cannot score ---------------------------

def test_rubric_gold_is_detected_as_unscoreable():
    from scene_memory.eval.e2e import is_rubric_gold

    assert is_rubric_gold(RUBRIC)


def test_short_gold_is_scoreable():
    from scene_memory.eval.e2e import is_rubric_gold

    assert not is_rubric_gold("blue")
    assert not is_rubric_gold("GPS system not functioning correctly")
    assert not is_rubric_gold("7 days. 8 days (including the last day) is also acceptable.")


def test_empty_gold_is_not_called_a_rubric():
    from scene_memory.eval.e2e import is_rubric_gold

    assert not is_rubric_gold("")


def test_long_enumeration_gold_stays_scoreable():
    """Length alone must not disqualify a gold. These are real answers with
    checkable content — calling them unscoreable would hide true failures."""
    from scene_memory.eval.e2e import is_rubric_gold

    assert not is_rubric_gold(
        "I attended three weddings. The couples were Rachel and Mike, "
        "Emily and Sarah, and Jen and Tom.")


def test_abstention_gold_stays_scoreable():
    """'You did not mention this' is a gold-abstain answer with its own
    handling (gold_wants_abstain), not an unscoreable rubric."""
    from scene_memory.eval.e2e import is_rubric_gold

    assert not is_rubric_gold(
        "You did not mention this information. You mentioned baking for your "
        "niece's birthday party but not your uncle's")


def test_numeric_zero_gold_is_not_treated_as_empty():
    """`str(gold or '')` silently turns a legitimate answer of 0 into ''."""
    from scene_memory.eval.e2e import is_rubric_gold, substring_match_relaxed

    assert not is_rubric_gold(0)
    assert substring_match_relaxed("the answer is 0", 0)


def test_e2e_counts_unscoreable_gold_separately():
    from scene_memory.eval.e2e import evaluate_e2e

    units = [MemoryUnit(id="u1", text="premiere pro advanced settings", ts=1)]
    examples = [Example(id="p1", units=units, query="recommend resources",
                        gold_unit_ids=["u1"], gold_answer=RUBRIC,
                        category="single-session-preference")]

    result = evaluate_e2e(examples, EchoClient("Try Premiere Pro tutorials."),
                          "topk", k=1, retriever_name="bm25")

    assert result.n_unscoreable == 1
    assert result.per_example[0].unscoreable is True


def test_unscoreable_questions_do_not_change_the_published_accuracy():
    """`overall` keeps counting them as misses, so old numbers reproduce; the
    correction is exposed as a separate field, not applied silently."""
    from scene_memory.eval.e2e import evaluate_e2e

    units = [MemoryUnit(id="u1", text="premiere pro", ts=1)]
    examples = [Example(id="p1", units=units, query="recommend resources",
                        gold_unit_ids=["u1"], gold_answer=RUBRIC,
                        category="single-session-preference"),
                Example(id="p2", units=units, query="what colour",
                        gold_unit_ids=["u1"], gold_answer="blue",
                        category="colour")]

    result = evaluate_e2e(examples, EchoClient("blue"), "topk", k=1,
                          retriever_name="bm25")

    assert result.overall == 0.5              # unchanged: rubric counts as a miss
    assert result.acc_scoreable == 1.0        # over the 1 question that can be scored


# --- 4. the rows have to survive into the JSON the commands write -----------

def test_e2e_rows_serialize_with_field_names():
    """`--out` writes asdict(result); a NamedTuple would serialize positionally
    and the consumer would have to know the field order to read it back."""
    import json
    from dataclasses import asdict

    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")
    payload = json.loads(json.dumps(asdict(result)))

    assert payload["retriever"] == "bm25"
    first = payload["per_example"][0]
    assert isinstance(first, dict), f"serialized positionally: {first!r}"
    assert first["id"] == "q1" and first["hit"] is True


def test_scene_reader_rows_serialize_with_field_names():
    import json
    from dataclasses import asdict

    from scene_memory.eval.sq_reader import eval_scene_reader

    result = eval_scene_reader(_examples(), EchoClient(""), EchoClient("blue"),
                               retriever_name="bm25", k=2, progress=False)
    payload = json.loads(json.dumps(asdict(result)))

    first = payload["per_example"][0]
    assert isinstance(first, dict), f"serialized positionally: {first!r}"
    assert first["id"] == "q1" and first["hit"] is True


if __name__ == "__main__":
    import traceback
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception:
                failures += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    sys.exit(1 if failures else 0)
