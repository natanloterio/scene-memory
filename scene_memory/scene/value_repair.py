"""Reparo determinístico do VALOR das triplas extraídas (write-side, pós-extração).

O extrator guarda o NÚCLEO do complemento (a data, o preço, o nome do serviço) e
descarta os modificadores que estavam na MESMA oração: o objeto a que a data se
refere, o lugar do evento, o nome do item recomendado. O que responde a pergunta
sobra no TEXTO da unidade que sustenta o slot — perda de write-side, que nenhuma
escolha de slot alcança.

Três correções, um passe, query-agnósticas (nada aqui olha para a pergunta):

1. JANELA DE ORAÇÃO — localiza no texto da unidade a frase de origem do objeto
   (a de maior cobertura dos tokens do objeto, >= 50%) e, dentro dela, a oração
   que contém o objeto (corte em vírgula/ponto-e-vírgula/dois-pontos ou conjunção
   de classe fechada) mais a oração imediatamente anterior — a que introduz o
   referente que a seguinte modifica. A fronteira é a do FATO ASSERIDO, não a da
   frase: anexar a frase inteira mede o mesmo ganho com o triplo do pedágio.

2. ECO DO COMPLEMENTO DO RÓTULO — quando a RELAÇÃO carrega um sintagma
   preposicional (classe fechada de preposições) cujo conteúdo não está no valor,
   o complemento é ecoado no valor. São os fatos em que a extração inverteu os
   papéis: deixou a proposição no rótulo e um comentário no valor.

3. CORPO DO ITEM DE ENUMERAÇÃO — quando a LINHA de origem do valor é um item de
   enumeração (bullet, "N." ou "N)"), o valor recupera o CORPO do item. O
   extrator emite uma tripla por item e guarda o TÍTULO, descartando o corpo —
   que é justamente o que o item asserta. Aqui a janela é a linha inteira:
   fronteira ESTRUTURAL (o item é a unidade que o autor delimitou), não a
   fronteira lexical da oração, que corta o item no seu cabeçalho.

Em ambos os casos só se anexa quando o trecho traz radical de conteúdo NOVO, com
o mesmo separador '; ' das coalescências aceitas (l2c2/l2c3). SUJEITO E RELAÇÃO
PASSAM INTACTOS — slot_key, menu e prompt do seletor ficam byte-idênticos e o
cache de extração não é tocado: é um reparo DENTRO do slot que o seletor já
escolhe, não um slot novo.
"""
from __future__ import annotations

import re

from ..types import MemoryUnit
from .query import _stem  # mesmo stemmer de sufixos do casamento relação<->query

Triple = tuple[str, str, str]

VALUE_SEP = "; "     # o separador das coalescências aceitas (l2c2/l2c3)

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# classes FECHADAS (função gramatical, não vocabulário de nenhum dev set):
# pontuação de aposto/coordenação + conjunções que abrem uma oração
_CLAUSE_BOUNDARY = re.compile(
    r"[,;:]|\b(?:and|but|so|because|which|that|while|when|although|though|"
    r"if|then)\b", re.IGNORECASE)
# preposições: o rótulo que carrega um sintagma preposicional guarda o
# complemento que deveria estar no valor
_LABEL_COMPLEMENT = re.compile(
    r"\b(?:at|in|on|from|with|by|near|into|onto|about|for|of|to)\b\s+"
    r"(?P<complement>.+)$", re.IGNORECASE)
_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)
# marcador de item de enumeração: bullet, "N." ou "N)" abrindo a linha — marca
# tipográfica de lista, não vocabulário de nenhum dev set
_ITEM_MARKER = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")

# fração dos tokens do objeto que a frase/oração precisa conter para ser tida
# como sua origem — metade: o extrator reescreve parte do span que copiou
_MIN_COVERAGE = 0.5


def _tokens(text: str) -> set[str]:
    return set(_PUNCTUATION.sub(" ", str(text).lower()).split())


def _stems(text: str) -> set[str]:
    return {_stem(token) for token in _tokens(text)}


def _coverage(fragment: str, object_tokens: set[str]) -> float:
    if not object_tokens:
        return 0.0
    return len(object_tokens & _tokens(fragment)) / len(object_tokens)


def _source_sentence(obj: str, text: str) -> str | None:
    """A frase do texto da unidade que mais cobre os tokens do objeto — None
    quando nenhuma alcança `_MIN_COVERAGE` (o valor não foi copiado dali)."""
    object_tokens = _tokens(obj)
    if not object_tokens:
        return None
    best: str | None = None
    best_coverage = 0.0
    for line in (text or "").split("\n"):
        for sentence in _SENTENCE_END.split(line):
            coverage = _coverage(sentence, object_tokens)
            if coverage > best_coverage:
                best, best_coverage = sentence.strip(), coverage
    return best if best_coverage >= _MIN_COVERAGE else None


def _clause_window(obj: str, sentence: str) -> str | None:
    """A oração que contém o objeto mais a oração imediatamente anterior — a que
    introduz o referente que a seguinte modifica."""
    clauses = [piece.strip() for piece in _CLAUSE_BOUNDARY.split(sentence)
               if piece and piece.strip()]
    object_tokens = _tokens(obj)
    if not clauses or not object_tokens:
        return None
    coverages = [_coverage(clause, object_tokens) for clause in clauses]
    best_index = max(range(len(clauses)), key=lambda index: coverages[index])
    if coverages[best_index] < _MIN_COVERAGE:
        return None
    return " ".join(clauses[max(0, best_index - 1): best_index + 1])


def _value_head(obj: str) -> str:
    """O núcleo do valor: o que precede o primeiro separador de composição — o
    span que o extrator copiou, antes de qualquer reparo já anexado."""
    return obj.split(VALUE_SEP)[0]


def _source_line(head: str, text: str) -> str | None:
    """A LINHA do texto que mais cobre os tokens do núcleo — None quando
    nenhuma alcança `_MIN_COVERAGE`. A linha é a unidade que o autor delimitou
    quando escreveu uma lista; a frase, não."""
    head_tokens = _tokens(head)
    if not head_tokens:
        return None
    best: str | None = None
    best_coverage = 0.0
    for line in (text or "").split("\n"):
        coverage = _coverage(line, head_tokens)
        if coverage > best_coverage:
            best, best_coverage = line.strip(), coverage
    return best if best_coverage >= _MIN_COVERAGE else None


def _item_body(obj: str, text: str) -> str | None:
    """O corpo do item de enumeração de onde o valor veio — None quando a linha
    de origem não é um item (aí não há enumeração partida a recompor)."""
    line = _source_line(_value_head(obj), text)
    if line is None or not _ITEM_MARKER.match(line):
        return None
    return _ITEM_MARKER.sub("", line)


def _appended(obj: str, fragment: str | None) -> str:
    """Concatena `fragment` ao objeto SÓ quando ele traz conteúdo novo."""
    if not fragment or _stems(fragment) <= _stems(obj):
        return obj
    return f"{obj}{VALUE_SEP}{fragment.lower()}"


def repair_value(relation: str, obj: str, text: str) -> str:
    """O valor recupera (1) os modificadores da sua própria oração de origem,
    (2) o complemento preposicional que ficou no RÓTULO e (3) o corpo do item de
    enumeração de onde veio. A relação entra apenas como LEITURA — quem a
    carrega (o slot) não é tocado."""
    if not obj:
        return obj
    sentence = _source_sentence(obj, text)
    repaired = _appended(obj, _clause_window(obj, sentence)) if sentence else obj
    label_complement = _LABEL_COMPLEMENT.search(relation or "")
    if label_complement:
        repaired = _appended(repaired, label_complement.group("complement").strip())
    return _appended(repaired, _item_body(obj, text))


def repair_triples(units: list[MemoryUnit],
                   triples_by_unit: dict[str, list[Triple]],
                   ) -> dict[str, list[Triple]]:
    """Aplica `repair_value` a todas as triplas, cada uma contra o texto da
    unidade que a asseriu. Dicionário NOVO — a extração cacheada em disco (e o
    dicionário do chamador) ficam intactos."""
    text_by_unit = {unit.id: unit.text for unit in units}
    return {unit_id: [(subject, relation,
                       repair_value(relation, obj, text_by_unit.get(unit_id, "")))
                      for subject, relation, obj in triples]
            for unit_id, triples in triples_by_unit.items()}
