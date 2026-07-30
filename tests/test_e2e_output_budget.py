"""The H1 arms must be able to answer at the same output budget.

Found 2026-07-30. `cmd_scene_read` calls `bump_num_predict(read_client,
READER_MIN_PREDICT)` = 64 (`commands/scene_read.py:27`); `cmd_e2e` never bumps,
so its reader runs at the client default of 32 (`reader/clients.py:20`). Every
H1 comparison in this repo has compared a raw reader capped at 32 output tokens
against a scene reader allowed 64.

Measured on the captured predictions: 11 of 356 scoreable `topk` answers are
truncated mid-word, 6 of them misses. That was a footnote when the H1 gap was
-0.073; after the a1 fix the gap is -0.014 (~5 questions) and 6 recoverable
answers decide it.

`_common.py:17-18` says "Do NOT swap the floors between commands — numbers were
published with these values." So the DEFAULT must not move: this adds an opt-in
flag, exactly as `--assistant-version` did, leaving every published e2e number
reproducible and making the fair comparison an explicit request.
"""
import argparse
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.commands._common import READER_MIN_PREDICT  # noqa: E402
from scene_memory.commands.e2e import add_e2e_parser, cmd_e2e  # noqa: E402
from scene_memory.commands.scene_read import add_scene_read_parser  # noqa: E402


class _StubClient:
    name = "stub"
    num_predict = 32          # the real default from reader/clients.py


class _StubResult:
    overall = 0.0
    by_category: dict = {}


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    add_e2e_parser(sub)
    add_scene_read_parser(sub)
    return parser.parse_args(argv)


@pytest.fixture
def budget(monkeypatch):
    """Run cmd_e2e against stubs; return the client's final num_predict."""
    import scene_memory.commands.e2e as e2e_module
    import scene_memory.eval.e2e as eval_module
    import scene_memory.reader.clients as clients_module

    client = _StubClient()
    monkeypatch.setattr(clients_module, "make_client", lambda name: client)
    monkeypatch.setattr(eval_module, "evaluate_e2e",
                        lambda *a, **k: _StubResult())
    monkeypatch.setattr(e2e_module.datasets, "load", lambda dataset: [])

    def _run(argv: list[str]) -> int:
        cmd_e2e(_parse(argv))
        return client.num_predict

    return _run


# --- the flag exists and defaults to today's behaviour ----------------------

def test_e2e_exposes_a_num_predict_flag():
    assert hasattr(_parse(["e2e"]), "num_predict")


def test_default_is_none_so_published_numbers_stay_reproducible():
    assert _parse(["e2e"]).num_predict is None


def test_default_leaves_the_client_at_its_own_default(budget):
    """No bump: 32, exactly what every published e2e number was run at."""
    assert budget(["e2e"]) == 32


# --- opting in ---------------------------------------------------------------

def test_num_predict_reaches_the_client(budget):
    assert budget(["e2e", "--num-predict", "64"]) == 64


def test_matching_the_scene_reader_is_expressible(budget):
    """The whole point: run the H1 arms at one budget."""
    assert budget(["e2e", "--num-predict", str(READER_MIN_PREDICT)]) == READER_MIN_PREDICT


def test_it_is_a_floor_not_an_override(budget):
    """bump_num_predict takes a max; a lower request must not shrink the client
    below what it already promises."""
    assert budget(["e2e", "--num-predict", "16"]) == 32


# --- the asymmetry this exists to close -------------------------------------

def test_scene_read_budget_is_unchanged():
    """scene-read keeps its documented floor; only e2e gained a knob."""
    assert READER_MIN_PREDICT == 64


def test_the_two_arms_can_be_run_at_one_budget(budget):
    e2e_budget = budget(["e2e", "--num-predict", "64"])
    assert e2e_budget == READER_MIN_PREDICT
