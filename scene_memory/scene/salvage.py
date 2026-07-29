"""Salvage de spans nomeados sob portão de endereçamento da menção (l3c1).

O extrator v4 tem um vão de recall sistemático em valores que são NOMES
(locais, marcas, títulos, datas mês-dia): ou dropa o fato ou empurra o nome
para a relação e deixa eco no valor. A CAPTURA aqui é regex puro (sem LLM)
sobre os turnos `user:` de uma sessão: sequências capitalizadas (com
conectores of/the/in/and internos), spans entre aspas e datas mês+dia, e
emite fatos (user, tokens-de-conteúdo-da-frase-menos-o-span, span).

O portão que decide o que entra na cena está em `compose_salvage`, e é o
ponto onde este módulo difere da versão l2c6 (que injetava toda menção
capturada): um span salvo não tem atributo — o RÓTULO dele é a frase que o
carrega. Injetar toda menção do palheiro multiplica a superfície endereçável
(medido: +23.4 slots sobre 46.3 de base) e desloca o seletor em acertos que
já funcionavam, custo que a medição l2c6 pagou inteiro (21 perdas contra 15
ganhos). O portão novo é o mesmo padrão do gate_assistant — endereçamento,
não conteúdo — aplicado ao rótulo: a menção só vira fato quando o contexto
da frase que a nomeia compartilha >= _MENTION_MIN_QUERY_OVERLAP tokens de
conteúdo stemizados com a pergunta, pelo tokenizador e stemmer do próprio
resolvedor. O rótulo é uma frase inteira (até _RELATION_TOKEN_CAP tokens),
então 1 token em comum é coincidência quase gratuita; a barra de 2 iguala a
especificidade de uma relação extraída de 2-3 tokens casando 1.

O portão olha o RÓTULO, nunca o VALOR: casar o span com a pergunta faria o
mecanismo recuperar a resposta pela própria resposta. E não desduplica
contra os valores do extrator LLM, de propósito: na falha de seleção o valor
já existe na cena mas sob um rótulo que a query não casa, e o ganho é
justamente o segundo portador com rótulo derivado do contexto da frase.

Composição read-time pelo padrão a1/l2c1: união em dict novo — o cache de
extração v4 fica byte-intacto.

Tudo aqui é mecanismo geral — nenhuma constante vem de pergunta alguma do
dev set: meses, pronomes e interjeições são fechados por ortografia inglesa,
e a barra do portão é calibrada pelo tamanho do rótulo, não por pergunta.
"""
from __future__ import annotations

import re

from ..text import tokenize
from ..types import MemoryUnit
from .canon import canon_relation
from .query import _query_tokens, _stemmed

_MONTH = (r"(?:January|February|March|April|May|June|July|August|September|"
          r"October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|"
          r"Oct|Nov|Dec)")
_DAY = r"\d{1,2}(?:st|nd|rd|th)?"
_MONTH_DAY = re.compile(
    rf"\b{_MONTH}\.?\s+{_DAY}\b|\b{_DAY}\s+(?:of\s+)?{_MONTH}\b")
# aspas retas ou tipográficas; o grupo exclui as próprias aspas
_QUOTED = re.compile(r'["“]([^"“”]{2,80})["”]')
_CAP_WORD = r"[A-Z][\w'&-]*"
_CONNECTOR = r"(?:of|the|in|and)"
_CAP_RUN = re.compile(rf"\b{_CAP_WORD}(?:(?:\s+{_CONNECTOR})*\s+{_CAP_WORD})*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_ROLE_LINE = re.compile(r"^([A-Za-z_]+):\s?(.*)$")
_WORD = re.compile(r"\w+")

# palavras que sozinhas não nomeiam nada — pronomes/artigos/interjeições da
# ortografia inglesa (capitalizados por posição ou por convenção, não por
# serem nomes); aparadas das bordas do span, e um span só disso é descartado
_NOISE = {"i", "i'm", "i've", "i'd", "i'll", "the", "a", "an", "my", "it",
          "we", "he", "she", "they", "you", "ok", "okay", "oh", "hey", "hi",
          "hello", "thanks", "yes", "no", "also", "anyway", "so", "well"}
_CONNECTOR_WORDS = {"of", "the", "in", "and"}
_TRIMMABLE = _NOISE | _CONNECTOR_WORDS
_SPEAKER_ROLES = {"user", "assistant", "system"}
_RELATION_TOKEN_CAP = 12    # a relação é rótulo de menu, não conteúdo

# barra do portão de endereçamento: quantos tokens de conteúdo stemizados o
# RÓTULO da menção precisa compartilhar com a pergunta para virar endereçável
# (ver o docstring do módulo: calibrada pelo tamanho do rótulo, não por
# pergunta alguma do dev set)
_MENTION_MIN_QUERY_OVERLAP = 2


def _user_turns(session_text: str) -> list[str]:
    """As linhas faladas pelo usuário, no formato `role: content` do loader
    (linhas sem prefixo de papel continuam o falante corrente)."""
    turns: list[str] = []
    speaking = False
    for line in session_text.splitlines():
        role_match = _ROLE_LINE.match(line)
        if role_match and role_match.group(1).lower() in _SPEAKER_ROLES:
            speaking = role_match.group(1).lower() == "user"
            if speaking and role_match.group(2).strip():
                turns.append(role_match.group(2))
        elif speaking and line.strip():
            turns.append(line)
    return turns


def _trim_cap_run(run: str, at_sentence_start: bool) -> str:
    """Apara ruído das bordas de uma sequência capitalizada. A 1a palavra de
    frase é capitalizada por ortografia, então um span de UMA palavra colado
    no início da frase não é evidência de nome — descartado."""
    words = run.split()
    while words and words[-1].lower() in _TRIMMABLE:
        words = words[:-1]
    if at_sentence_start:
        while words and words[0].lower() in _TRIMMABLE:
            words = words[1:]
    if not words or all(word.lower() in _TRIMMABLE for word in words):
        return ""
    if at_sentence_start and len(words) == 1:
        return ""
    return " ".join(words)


def _drop_overlaps(candidates: list[tuple[int, int, str]]) -> list[str]:
    """Mantém o span mais longo de cada região (aspas englobam a sequência
    capitalizada interna); saída em ordem de aparição na frase."""
    ordered = sorted(candidates, key=lambda span: (span[0] - span[1], span[0]))
    kept: list[tuple[int, int, str]] = []
    for start, end, text in ordered:
        overlaps = any(start < kept_end and kept_start < end
                       for kept_start, kept_end, _text in kept)
        if text and not overlaps:
            kept.append((start, end, text))
    return [text for _start, _end, text in sorted(kept)]


def _named_spans(sentence: str) -> list[str]:
    """Spans nomeados de UMA frase: entre aspas, data mês+dia, sequência
    capitalizada (conectores of/the/in/and internos permitidos)."""
    candidates = [(match.start(), match.end(), match.group(1).strip())
                  for match in _QUOTED.finditer(sentence)]
    candidates += [(match.start(), match.end(), match.group(0))
                   for match in _MONTH_DAY.finditer(sentence)]
    candidates += [(match.start(), match.end(),
                    _trim_cap_run(match.group(0), match.start() == 0))
                   for match in _CAP_RUN.finditer(sentence)]
    return _drop_overlaps(candidates)


def _normalize(span: str) -> str:
    collapsed = re.sub(r"\s+", " ", span.strip().lower())
    return collapsed.strip(".,;:!?")


def _relation_for(sentence: str, span: str) -> str:
    """Rótulo do fato: os tokens de conteúdo da frase MENOS os do span — o
    contexto da menção vira o nome do slot ('signed up for' -> 'Boston
    Marathon'), que é o que o seletor de query consegue casar."""
    span_tokens = {token.lower() for token in _WORD.findall(span)}
    context = [token for token in tokenize(sentence)
               if token not in span_tokens]
    return " ".join(context[:_RELATION_TOKEN_CAP])


def _covered(span: str, salvaged_tokens: set[str]) -> bool:
    span_tokens = [token.lower() for token in _WORD.findall(span)]
    return bool(span_tokens) and all(token in salvaged_tokens
                                     for token in span_tokens)


def salvage_session_facts(unit: MemoryUnit) -> list[tuple[str, str, str]]:
    """Fatos (user, contexto-da-frase, span) salvos dos turnos `user:` da
    sessão. Portão de auto-dedup: um span cujos tokens um span JÁ SALVO desta
    sessão cobre é pulado ('Samsung Galaxy' depois de 'Samsung Galaxy S22');
    ver o docstring do módulo para o porquê de NÃO desduplicar contra os
    valores do extrator LLM. Função pura: não muta a unidade."""
    facts: list[tuple[str, str, str]] = []
    salvaged_tokens: set[str] = set()      # acumulador local (idioma do repo)
    for turn in _user_turns(unit.text):
        for sentence in _SENTENCE_SPLIT.split(turn):
            for span in _named_spans(sentence):
                obj = _normalize(span)
                if not obj or _covered(obj, salvaged_tokens):
                    continue
                relation = _relation_for(sentence, span)
                if not relation:
                    continue
                salvaged_tokens.update(_WORD.findall(obj))
                facts.append(("user", relation, obj))
    return facts


def _addresses_query(relation: str, query_stems: set[str]) -> bool:
    """O rótulo da menção endereça a pergunta? Compara os tokens de conteúdo
    stemizados dos dois lados pelo caminho que o resolvedor usa (canon_relation
    + _stemmed), então o portão prevê o casamento que o próprio seletor fará."""
    label_stems = _stemmed(canon_relation(relation))
    return len(label_stems & query_stems) >= _MENTION_MIN_QUERY_OVERLAP


def addressable_salvage(unit: MemoryUnit, query: str) -> list[tuple[str, str, str]]:
    """Os fatos salvos da sessão cujo RÓTULO endereça a pergunta. A captura é
    query-agnóstica (`salvage_session_facts`); só a exposição é gateada, e o
    valor salvo nunca é comparado com a pergunta (ver docstring do módulo)."""
    query_stems = _stemmed(_query_tokens(query))
    if not query_stems:
        return []
    return [(subject, relation, obj)
            for subject, relation, obj in salvage_session_facts(unit)
            if _addresses_query(relation, query_stems)]


def compose_salvage(units: list[MemoryUnit],
                    facts: dict[str, list[tuple[str, str, str]]],
                    query: str,
                    ) -> dict[str, list[tuple[str, str, str]]]:
    """União read-time (padrão a1/l2c1): para cada sessão, os fatos extraídos
    seguidos das menções salvas que endereçam a pergunta. Dict NOVO com listas
    novas — o dict de entrada (e o cache de onde ele veio) ficam intactos."""
    return {unit.id: list(facts.get(unit.id, [])) + addressable_salvage(unit, query)
            for unit in units}
