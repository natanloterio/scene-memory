"""`scene-read` must be able to reach the a1 assistant extractor.

Backlog item 4 of results/real_benchmarks/NEXT_PHASE.md. The frozen v4 extractor
takes USER facts only, so the 56 `single-session-assistant` questions were
structurally unanswerable by the scene path while the raw reader scored 0.625 on
them. HEAD added an `a1` assistant extractor and `eval_scene_reader()` accepts an
`assistant_version` argument -- but only `scene-query-conv` exposed a flag for
it, so the fix could not be tested on the H1 arm from the command line.

The defaults here deliberately preserve the pre-existing behaviour
(`assistant_version=None`, `gate_assistant=False`). H1 compares this command
against the raw reader; flipping a default would silently change what the
published arm measures, which is the same class of bug as the grep/bm25
confound that `test_eval_instrumentation.py` documents.
"""
import argparse
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.commands.scene_read import (  # noqa: E402
    add_scene_read_parser,
    cmd_scene_read,
)


class _StubClient:
    name = "stub"


class _StubResult:
    """Just enough surface for the command's summary line."""
    acc = 0.0
    by_kind: dict = {}
    avg_words = 0.0


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_scene_read_parser(parser.add_subparsers())
    return parser.parse_args(argv)


@pytest.fixture
def forwarded(monkeypatch):
    """Run cmd_scene_read against stubs and capture eval_scene_reader kwargs."""
    import scene_memory.commands.scene_read as scene_read_module
    import scene_memory.eval.scene_query as scene_query_module
    import scene_memory.reader.clients as clients_module

    captured: dict = {}

    def _fake_eval(examples, extract_client, read_client, **kwargs):
        captured.update(kwargs)
        return _StubResult()

    monkeypatch.setattr(scene_query_module, "eval_scene_reader", _fake_eval)
    monkeypatch.setattr(clients_module, "make_client", lambda name: _StubClient())
    monkeypatch.setattr(scene_read_module, "load_limited", lambda dataset, limit: [])
    monkeypatch.setattr(scene_read_module, "asdict", lambda result: {})

    def _run(argv: list[str]) -> dict:
        cmd_scene_read(_parse(argv))
        return captured

    return _run


# --- the flag exists ---------------------------------------------------------

def test_scene_read_exposes_assistant_version():
    """grep -c assistant scene_memory/commands/scene_read.py was 0."""
    assert _parse(["scene-read"]).assistant_version is not None


def test_assistant_version_accepts_the_same_choices_as_scene_query_conv():
    assert _parse(["scene-read", "--assistant-version", "a1"]).assistant_version == "a1"
    assert _parse(["scene-read", "--assistant-version", "none"]).assistant_version == "none"


def test_assistant_version_rejects_an_unknown_extractor():
    with pytest.raises(SystemExit):
        _parse(["scene-read", "--assistant-version", "a2"])


# --- defaults preserve the measured behaviour --------------------------------

def test_default_leaves_the_assistant_extractor_off(forwarded):
    """H1's scene arm must keep measuring what it measured before this flag."""
    assert forwarded(["scene-read"])["assistant_version"] is None


def test_default_leaves_the_addressing_gate_off(forwarded):
    assert forwarded(["scene-read"])["gate_assistant"] is False


# --- the flag actually reaches eval_scene_reader -----------------------------

def test_a1_reaches_eval_scene_reader(forwarded):
    assert forwarded(["scene-read", "--assistant-version", "a1"])["assistant_version"] == "a1"


def test_none_is_translated_to_the_python_none(forwarded):
    """`eval_scene_reader` switches on truthiness, so the string 'none' would
    silently turn the extractor ON -- the opposite of what was asked for."""
    assert forwarded(["scene-read", "--assistant-version", "none"])["assistant_version"] is None


def test_gate_assistant_reaches_eval_scene_reader(forwarded):
    assert forwarded(["scene-read", "--gate-assistant"])["gate_assistant"] is True


def test_assistant_version_and_gate_compose(forwarded):
    """The speaker-gap measurement needs both: a1 facts, gated on addressing,
    which is the composition scene-query-conv already runs."""
    kwargs = forwarded(["scene-read", "--assistant-version", "a1", "--gate-assistant"])
    assert (kwargs["assistant_version"], kwargs["gate_assistant"]) == ("a1", True)


# --- the flag must not disturb the rest of the arm ---------------------------

def test_existing_scene_read_defaults_are_untouched():
    args = _parse(["scene-read"])
    assert (args.retriever, args.k, args.version, args.extract_passes) == ("bm25", 5, "v2", 1)
