"""Salvage seletivo com gate de query e contexto (l3c3).

Implementa um mecanismo de salvage seletivo que recupere spans nomeados de turnos
do usuário, mas com um gate mais refinado que considere tanto a relevância da query
quanto o contexto da menção. Este mecanismo prioriza spans que estão em contexto
próximo a informações relevantes e que têm alguma sobreposição lexical com a query.

O mecanismo herda a captura de spans nomeados de salvage.py, mas aplica um gate
mais refinado que considera tanto a relevância da query quanto o contexto da menção.
"""
from __future__ import annotations

from ..types import MemoryUnit
from .salvage import (
    salvage_session_facts,
    _stemmed,
    _query_tokens,
    canon_relation,
    _addresses_query,
    _MENTION_MIN_QUERY_OVERLAP,
    _user_turns,
    _SENTENCE_SPLIT,
    _named_spans
)


def _extract_context_around_mention(sentence: str, span: str, window_size: int = 3) -> list[str]:
    """Extrai o contexto ao redor de uma menção em uma sentença.

    Args:
        sentence: A sentença completa
        span: O span nomeado
        window_size: Número de tokens antes/depois do span para considerar contexto

    Returns:
        Lista de tokens no contexto ao redor da menção
    """
    # Tokenizar a sentença
    words = sentence.split()
    span_words = span.split()

    if not span_words:
        return []

    # Encontrar a posição aproximada do span na sentença
    try:
        # Procurar o primeiro e último token do span
        first_token = span_words[0]
        last_token = span_words[-1]

        first_idx = None
        last_idx = None

        # Encontrar índice do primeiro token do span
        for i, word in enumerate(words):
            if first_token.lower() in word.lower():
                first_idx = i
                break

        # Encontrar índice do último token do span
        for i in range(len(words) - 1, -1, -1):
            if last_token.lower() in words[i].lower():
                last_idx = i
                break

        if first_idx is None or last_idx is None:
            # Se não encontrar, usar uma aproximação mais simples
            span_start = sentence.lower().find(span.lower())
            if span_start == -1:
                return []

            # Estimar posição baseada no início do span
            context_start = max(0, span_start - 20)
            context_end = min(len(sentence), span_start + len(span) + 20)
            context_text = sentence[context_start:context_end]
            return context_text.split()

        # Extrair contexto antes e depois do span
        start_context_idx = max(0, first_idx - window_size)
        end_context_idx = min(len(words), last_idx + 1 + window_size)

        context_before = words[start_context_idx:first_idx]
        context_after = words[last_idx + 1:end_context_idx]

        return context_before + context_after

    except Exception:
        # Em caso de erro, retornar contexto vazio
        return []


def _context_addresses_query(context_tokens: list[str], query_stems: set[str]) -> bool:
    """Verifica se o contexto tem sobreposição lexical com a query.

    Args:
        context_tokens: Lista de tokens no contexto
        query_stems: Stems da query para comparação

    Returns:
        True se houver sobreposição significativa, False caso contrário
    """
    if not context_tokens or not query_stems:
        return False

    # Tokenizar e stemizar o contexto
    context_text = " ".join(context_tokens)
    context_stems = _stemmed(_query_tokens(context_text))

    # Verificar sobreposição
    overlap = len(context_stems & query_stems)

    # Considerar contexto relevante se tiver pelo menos 1 token em comum
    # (menos restritivo que o gate principal)
    return overlap >= 1


def _gated_addresses_query(relation: str, query_stems: set[str],
                          sentence: str, span: str) -> bool:
    """Gate refinado que considera tanto a query quanto o contexto da menção.

    Args:
        relation: Rótulo da menção
        query_stems: Stems da query
        sentence: Sentença onde a menção aparece
        span: O span nomeado

    Returns:
        True se a menção deve ser incluída, False caso contrário
    """
    # Verificação padrão de endereçamento (sobreposição direta)
    if _addresses_query(relation, query_stems):
        return True

    # Verificação adicional com contexto
    # Extrair contexto ao redor da menção
    context_tokens = _extract_context_around_mention(sentence, span)

    # Verificar se o contexto endereça a query
    if _context_addresses_query(context_tokens, query_stems):
        # Se o contexto é relevante, verificar se há alguma sobreposição
        # lexical mínima entre o rótulo e a query (mesmo que menor que o padrão)
        label_stems = _stemmed(canon_relation(relation))
        direct_overlap = len(label_stems & query_stems)

        # Permitir passar com apenas 1 token em comum se o contexto for relevante
        if direct_overlap >= 1:
            return True

    return False


def gated_salvage_session_facts(unit: MemoryUnit, query: str) -> list[tuple[str, str, str]]:
    """Fatos salvos da sessão filtrados por um gate que considera query e contexto.

    Implementa um mecanismo de salvage seletivo que recupere spans nomeados de
    turnos do usuário, mas com um gate mais refinado que considere tanto a
    relevância da query quanto o contexto da menção.

    Args:
        unit: Unidade de memória
        query: Query de busca

    Returns:
        Lista de triplas (sujeito, relação, objeto) filtradas
    """
    # Preparar stems da query para comparação
    query_stems = _stemmed(_query_tokens(query))
    if not query_stems:
        return []

    # Obter fatos salvos padrão
    facts: list[tuple[str, str, str]] = []
    salvaged_tokens: set[str] = set()

    from ..text import tokenize
    import re
    _WORD = re.compile(r"\w+")

    for turn in _user_turns(unit.text):
        for sentence in _SENTENCE_SPLIT.split(turn):
            for span in _named_spans(sentence):
                # Normalizar o span
                collapsed = re.sub(r"\s+", " ", span.strip().lower())
                obj = collapsed.strip(".,;:!?")

                if not obj:
                    continue

                # Verificar cobertura (auto-dedup)
                span_tokens = [token.lower() for token in _WORD.findall(obj)]
                if span_tokens and all(token in salvaged_tokens for token in span_tokens):
                    continue

                # Obter relação (contexto da frase MENOS os tokens do span)
                from .salvage import _RELATION_TOKEN_CAP
                span_token_set = {token.lower() for token in _WORD.findall(span)}
                context = [token for token in tokenize(sentence)
                          if token not in span_token_set]
                relation = " ".join(context[:_RELATION_TOKEN_CAP])

                if not relation:
                    continue

                # Aplicar gate refinado
                if _gated_addresses_query(relation, query_stems, sentence, span):
                    salvaged_tokens.update(_WORD.findall(obj))
                    facts.append(("user", relation, obj))

    return facts


def compose_gated_salvage(units: list[MemoryUnit],
                         facts: dict[str, list[tuple[str, str, str]]],
                         query: str,
                         ) -> dict[str, list[tuple[str, str, str]]]:
    """União read-time com gate refinado: para cada sessão, os fatos extraídos
    seguidos das menções salvas que endereçam a pergunta considerando contexto.

    Dict NOVO com listas novas — o dict de entrada (e o cache de onde ele veio)
    ficam intactos.
    """
    return {unit.id: list(facts.get(unit.id, [])) + gated_salvage_session_facts(unit, query)
            for unit in units}