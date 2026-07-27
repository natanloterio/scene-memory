"""Normalização estrutural WRITE-SIDE das triplas do extrator (Stage mh).

O gargalo medido do multi-hop não é a leitura: é o slot split — o extrator
emite 'the chairperson of fatah'|'is'|... e o update contrafactual cai num slot
cuja relação canônica é vazia, invisível ao slot.current e sem ponte. Ablação
da pesquisa: 71/100 (cena crua) vs 96/100 (normalizada), MESMA travessia.

Regras determinísticas (regex, milissegundos — na escala 262k substitui horas
de re-extração LLM), aplicadas só quando a relação não carrega sinal:
padrões nomeados primeiro (educated/child/head of state|government/produced),
depois o genérico 'the R of X'. Objetos perdem wrappers de template
('the city of london' -> 'london').

O que não tem conserto determinístico (ex.: sujeito 'the author', entidade
perdida na extração — f200) NUNCA é adivinhado: fica como veio e entra em
`needs_reextraction`, o parse-rate é contador obrigatório (no-silent-caps).
"""
from __future__ import annotations

import re

from . import canon

Triple = tuple[str, str, str]

# relação sem conteúdo canônico => o sinal está (ou deveria estar) no sujeito
_SUBJECT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^(?:the )?univ(?:ersity|eristy) where (?P<s>.+?) was educated$", re.IGNORECASE),
     "educated at"),
    (re.compile(r"^(?P<s>.+?)'s child$", re.IGNORECASE), "child"),
    (re.compile(r"^(?:the )?(?:name of the )?current head of state (?:of|in) (?P<s>.+)$", re.IGNORECASE),
     "head of state"),
    (re.compile(r"^(?:the )?(?:name of the )?current head of the (?P<s>.+?) government$", re.IGNORECASE),
     "head of government"),
    (re.compile(r"^(?:the )?company that produced (?P<s>.+)$", re.IGNORECASE), "produced by"),
    (re.compile(r"^(?:the )?type of music that (?P<s>.+?) plays$", re.IGNORECASE), "music genre"),
    # genérico por último: 'the R of X' -> (X, R)
    (re.compile(r"^the (?P<r>.+?) of (?P<s>.+)$", re.IGNORECASE), ""),
]

_OBJ_WRAPPER = re.compile(
    r"^the (?:sport|country|religion|city|language|continent|field|position|company)\s+of\s+",
    re.IGNORECASE)


def _strip_object(obj: str) -> str:
    return _OBJ_WRAPPER.sub("", obj).strip()


def norm_triple(subject: str, relation: str, obj: str) -> Triple | None:
    """Tripla normalizada; a mesma tripla se saudável; None se irrecuperável.

    None significa: a relação não carrega sinal E o sujeito não casa com nenhum
    padrão que recupere a entidade — caso para re-extração dirigida, não para
    heurística que inventaria um slot errado em silêncio.
    """
    obj = _strip_object(obj)
    if canon.canon_relation(relation):
        return subject, relation, obj
    for pattern, fixed_relation in _SUBJECT_PATTERNS:
        match = pattern.match(subject.strip())
        if not match:
            continue
        new_subject = match.group("s").strip()
        new_relation = fixed_relation or match.group("r").strip()
        if new_subject and canon.canon_relation(new_relation):
            return new_subject, new_relation, obj
    return None


def normalize_triples(triples: dict[str, Triple]) -> tuple[dict[str, Triple], dict]:
    """Aplica norm_triple a todas; irrecuperáveis passam INTACTAS e são listadas.

    stats: total, subject_fixed, object_stripped, needs_reextraction (fids) —
    o parse-rate declarado que a pesquisa exigiu como guarda contra misses
    silenciosos.
    """
    normalized: dict[str, Triple] = {}
    stats = {"total": len(triples), "subject_fixed": 0, "object_stripped": 0,
             "needs_reextraction": []}
    for fid, (subject, relation, obj) in triples.items():
        result = norm_triple(subject, relation, obj)
        if result is None:
            normalized[fid] = (subject, relation, obj)
            stats["needs_reextraction"].append(fid)
            continue
        normalized[fid] = result
        if result[0] != subject:
            stats["subject_fixed"] += 1
        if result[2] != obj:
            stats["object_stripped"] += 1
    return normalized, stats
