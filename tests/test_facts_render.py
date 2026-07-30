"""Fitting memory into a token budget.

The old render_scene emitted every slot in the scene, unranked — about 1300
words whether the caller had room or not. That, not deduplication, is the token
problem: 82.3% of slots hold exactly one value, so there is little to dedup.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory.facts import Qualifier, Statement, TextSpan  # noqa: E402
from scene_memory.facts.render import (  # noqa: E402
    estimate_tokens,
    rank,
    render_budgeted,
    render_statement,
)

AT = datetime(2026, 7, 30, 12, 0, 0)


def _statement(subject: str, relation: str, obj: str, minutes: int = 0,
               quals: tuple = (), source: str | None = None) -> Statement:
    """`source` is the clause the fact was extracted from. Real statements carry
    one; defaulting it to the bare object would make ranking tests unrealistic,
    since ranking scores the source clause too."""
    span_text = obj if source is None else source
    return Statement(
        subject=subject, relation=relation, object=obj, speaker="user",
        observed_at=AT + timedelta(minutes=minutes),
        provenance=TextSpan(source_id="t1", start=0, end=len(span_text), text=span_text),
        qualifiers=quals,
    )


def test_a_statement_renders_compactly():
    line = render_statement(_statement("user", "lives_in", "Lisbon"))
    assert line == "user lives_in: Lisbon"


def test_qualifiers_are_rendered():
    line = render_statement(_statement(
        "user", "visited", "MoMA",
        quals=(Qualifier("time", "2023-01-08"), Qualifier("participant", "my sister"))))
    assert line == "user visited: MoMA [time: 2023-01-08] [participant: my sister]"


def test_ranking_puts_query_relevant_statements_first():
    """The query shares no vocabulary with the terse triple 'user lives_in
    Lisbon' — only with the clause it came from. That is the realistic case and
    the reason _document scores the source text."""
    statements = [
        _statement("user", "owns", "a bicycle", source="I own a bicycle"),
        _statement("user", "lives_in", "Lisbon", source="I live in Lisbon"),
    ]
    assert rank(statements, "where does the user live")[0].object == "Lisbon"


def test_ranking_falls_back_to_the_triple_without_a_source_clause():
    """FieldRef-provenance facts have no span text; they must still rank."""
    statements = [_statement("user", "owns", "a bicycle"),
                  _statement("user", "lives_in", "Lisbon")]
    assert rank(statements, "lisbon")[0].object == "Lisbon"


def test_ranking_is_deterministic():
    statements = [_statement("user", "owns", "a bicycle"),
                  _statement("user", "lives_in", "Lisbon")]
    assert rank(statements, "lisbon") == rank(statements, "lisbon")


def test_rendering_never_exceeds_the_budget():
    statements = [_statement("user", "owns", f"item number {n}") for n in range(50)]
    text, kept, dropped, tokens = render_budgeted(statements, "item", budget_tokens=20)
    assert tokens <= 20
    assert len(kept) + dropped == 50


def test_dropped_is_reported_not_hidden():
    """Silent truncation is untrustworthy in the same way a hallucination is."""
    statements = [_statement("user", "owns", f"item {n}") for n in range(10)]
    _, kept, dropped, _ = render_budgeted(statements, "item", budget_tokens=8)
    assert dropped > 0
    assert dropped == 10 - len(kept)


def test_a_generous_budget_keeps_everything():
    statements = [_statement("user", "owns", f"item {n}") for n in range(5)]
    _, kept, dropped, _ = render_budgeted(statements, "item", budget_tokens=10_000)
    assert (len(kept), dropped) == (5, 0)


def test_a_zero_budget_returns_nothing_rather_than_raising():
    statements = [_statement("user", "lives_in", "Lisbon")]
    text, kept, dropped, tokens = render_budgeted(statements, "live", budget_tokens=0)
    assert (text, kept, dropped, tokens) == ("", (), 1, 0)


def test_an_empty_store_renders_empty():
    assert render_budgeted([], "anything", budget_tokens=100) == ("", (), 0, 0)


def test_a_custom_token_counter_is_honoured():
    statements = [_statement("user", "lives_in", "Lisbon")]
    _, kept, _, _ = render_budgeted(statements, "live", budget_tokens=3,
                                    count_tokens=lambda text: len(text))
    assert kept == ()


def test_the_returned_text_never_busts_the_budget_under_a_real_counter():
    """Regression. Costs were summed per line while the text is joined with
    newlines, so the returned string exceeded the budget by one separator per
    extra line — invisible under the default whitespace counter, real under any
    tokenizer that charges for '\\n'."""
    statements = [_statement("user", "owns", obj) for obj in ("aaa", "bbb", "ccc", "ddd")]
    for budget in range(1, 40):
        text, kept, dropped, tokens = render_budgeted(
            statements, "owns", budget_tokens=budget, count_tokens=len)
        assert len(text) <= budget, f"budget {budget}: returned {len(text)} chars"
        assert tokens == len(text), f"budget {budget}: reported {tokens}, actual {len(text)}"
        assert len(kept) + dropped == len(statements)


def test_a_negative_budget_is_rejected():
    """No return value can satisfy `tokens <= budget` for a negative budget, so
    fail loudly instead of returning something that violates the contract."""
    import pytest
    with pytest.raises(ValueError):
        render_budgeted([], "anything", budget_tokens=-1)


def test_a_field_ref_statement_ranks_without_a_span():
    """FieldRef provenance genuinely has no `.text`. The previous test claimed
    to cover this but used the TextSpan helper, so the path never ran."""
    from scene_memory.facts import FieldRef
    tool_fact = Statement(
        subject="config.yaml", relation="sha256", object="abc123", speaker="tool",
        observed_at=AT, provenance=FieldRef(source_id="tool:read#3", path="result.path"))
    prose_fact = _statement("user", "lives_in", "Lisbon", source="I live in Lisbon")
    ordered = rank([tool_fact, prose_fact], "sha256 of the config")
    assert ordered[0].object == "abc123"
    text, kept, _, _ = render_budgeted([tool_fact], "sha256", budget_tokens=50)
    assert "abc123" in text


def test_estimate_tokens_counts_whitespace_words():
    assert estimate_tokens("user lives_in: Lisbon") == 3
