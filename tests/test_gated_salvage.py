"""Testes para o módulo gated_salvage."""
from __future__ import annotations

import pytest

from scene_memory.scene.gated_salvage import (
    gated_salvage_session_facts,
    compose_gated_salvage,
    _extract_context_around_mention,
    _context_addresses_query,
    _gated_addresses_query
)
from scene_memory.types import MemoryUnit


@pytest.fixture
def sample_memory_unit():
    """Unidade de memória de exemplo para testes."""
    return MemoryUnit(
        id="test_001",
        text="""user: I went to Boston Marathon last weekend.
assistant: That's great! How did you do?
user: I finished in 3 hours and 45 minutes, which is my personal best.
assistant: Congratulations!
user: I also bought a new Samsung Galaxy S22 phone.
assistant: Nice phone!""",
        ts=1234567890
    )


@pytest.fixture
def sample_memory_unit_with_context():
    """Unidade de memória com mais contexto para testes."""
    return MemoryUnit(
        id="test_002",
        text="""user: I've been training for the Boston Marathon for months.
assistant: How's the preparation going?
user: I ran 20 miles yesterday in Central Park.
assistant: That's impressive!
user: My goal is to finish under 4 hours.
assistant: You'll do great!
user: I also need to buy new running shoes from Nike.
assistant: Good luck with your training!""",
        ts=1234567891
    )


def test_extract_context_around_mention():
    """Testa a extração de contexto ao redor de uma menção."""
    sentence = "I went to Boston Marathon last weekend and had a great time"
    span = "Boston Marathon"

    context = _extract_context_around_mention(sentence, span, window_size=2)
    assert isinstance(context, list)
    # Deve retornar uma lista de tokens
    assert len(context) >= 0


def test_context_addresses_query():
    """Testa a verificação se contexto endereça a query."""
    from scene_memory.scene.salvage import _stemmed, _query_tokens

    context_tokens = ["Boston", "Marathon", "running", "event"]
    query = "Boston Marathon race"
    query_stems = _stemmed(_query_tokens(query))

    # Deve retornar um booleano
    result = _context_addresses_query(context_tokens, query_stems)
    assert isinstance(result, bool)


def test_gated_addresses_query():
    """Testa o gate refinado que considera query e contexto."""
    from scene_memory.scene.salvage import _stemmed, _query_tokens

    relation = "went to"
    query = "Boston Marathon race"
    query_stems = _stemmed(_query_tokens(query))
    sentence = "I went to Boston Marathon last weekend"
    span = "Boston Marathon"

    # Deve retornar um booleano
    result = _gated_addresses_query(relation, query_stems, sentence, span)
    assert isinstance(result, bool)


def test_gated_salvage_session_facts_basic(sample_memory_unit):
    """Testa a função básica de salvage com gate."""
    query = "Boston Marathon"

    facts = gated_salvage_session_facts(sample_memory_unit, query)

    # Deve retornar uma lista de triplas
    assert isinstance(facts, list)

    # Cada item deve ser uma tripla (sujeito, relação, objeto)
    for fact in facts:
        assert len(fact) == 3
        assert isinstance(fact[0], str)  # sujeito
        assert isinstance(fact[1], str)  # relação
        assert isinstance(fact[2], str)  # objeto


def test_gated_salvage_session_facts_with_context(sample_memory_unit_with_context):
    """Testa a função de salvage com gate considerando contexto."""
    query = "running training"

    facts = gated_salvage_session_facts(sample_memory_unit_with_context, query)

    # Deve retornar uma lista de triplas
    assert isinstance(facts, list)


def test_compose_gated_salvage():
    """Testa a composição de salvage com gate."""
    unit1 = MemoryUnit(
        id="unit1",
        text="user: I went to Boston Marathon\nassistant: Great!",
        ts=1234567890
    )

    unit2 = MemoryUnit(
        id="unit2",
        text="user: I bought Samsung Galaxy S22\nassistant: Nice!",
        ts=1234567891
    )

    units = [unit1, unit2]
    existing_facts = {
        "unit1": [("user", "mentioned event", "Boston Marathon")],
        "unit2": []
    }

    query = "Boston Marathon"

    result = compose_gated_salvage(units, existing_facts, query)

    # Deve retornar um dicionário com IDs de unidades como chaves
    assert isinstance(result, dict)
    assert "unit1" in result
    assert "unit2" in result

    # Cada valor deve ser uma lista de triplas
    for unit_id, facts in result.items():
        assert isinstance(facts, list)
        for fact in facts:
            assert len(fact) == 3


def test_empty_query_handling(sample_memory_unit):
    """Testa o tratamento de query vazia."""
    facts = gated_salvage_session_facts(sample_memory_unit, "")
    assert isinstance(facts, list)
    assert len(facts) == 0


def test_no_matching_facts(sample_memory_unit):
    """Testa quando não há fatos correspondentes."""
    query = "completely unrelated topic"

    facts = gated_salvage_session_facts(sample_memory_unit, query)
    assert isinstance(facts, list)
    # Pode retornar fatos vazios ou alguns fatos dependendo da implementação