"""Eval rows must carry the predicted answer.

Found 2026-07-30: `_ReadRow` and `E2ERow` recorded `hit` but not `pred`, which
was computed and discarded. With only a boolean per question there is no way to
tell "computed the date wrong" from "computed it right, phrased it wrong" — so
every hypothesis about WHY the reader fails was unfalsifiable without a re-run.

Additive: `hit`, `overall` and `acc` keep their meaning, so previously published
numbers stay reproducible.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.types import Example, MemoryUnit  # noqa: E402


class EchoClient:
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


def test_e2e_rows_carry_the_prediction():
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")

    assert [row.pred for row in result.per_example] == ["blue", "blue"]


def test_scene_reader_rows_carry_the_prediction():
    from scene_memory.eval.sq_reader import eval_scene_reader

    result = eval_scene_reader(_examples(), EchoClient(""), EchoClient("blue"),
                               retriever_name="bm25", k=2, progress=False)

    assert [row.pred for row in result.per_example] == ["blue", "blue"]


def test_the_prediction_explains_the_hit():
    """The point of capturing pred: a failure row must show what was answered."""
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")
    miss = [row for row in result.per_example if not row.hit]

    assert len(miss) == 1
    assert miss[0].id == "q2"
    assert miss[0].pred == "blue"  # answered 'blue' to the grass question


def test_prediction_survives_serialization():
    """`--out` writes asdict(result); a field that does not serialize is not
    available to any downstream analysis."""
    import json
    from dataclasses import asdict

    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")
    payload = json.loads(json.dumps(asdict(result)))

    assert payload["per_example"][0]["pred"] == "blue"


def test_hit_and_overall_are_unchanged_by_capture():
    """Additive only — the published basis must not move."""
    from scene_memory.eval.e2e import evaluate_e2e

    result = evaluate_e2e(_examples(), EchoClient("blue"), "topk", k=2,
                          retriever_name="bm25")

    assert [row.hit for row in result.per_example] == [True, False]
    assert result.overall == 0.5
