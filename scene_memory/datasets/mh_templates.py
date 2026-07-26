"""Template parser + backward gold-chain derivation for MAB multi-hop (mh_*).

The mh rows are templated (MQuAKE-derived): ~25 closed sentence families over
455 facts. Parsing the RAW LINES (never the LLM triples — that would measure
the extractor with itself) gives judge-free (subject, relation, object) with
100% coverage, which enables gold CHAIN derivation by backward chaining:

    final fact  = line whose object == answer AND current in its slot
    bridges     = current facts whose object == subject of the next hop
    anchor      = hop-1 subject verbatim in the question

Current per slot = highest line index (same latest-wins the benchmark uses).
Questions whose gold requires a SUPERSEDED value get None — these are dataset
inconsistencies (q44/q67/q86/q98 in mh_6k), excluded by pre-registered rule
and always counted, never silently dropped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..scene import canon

_NUM = re.compile(r"^\s*(\d+)\.\s*(.*)$")

# typos do gerador preservados no dado, corrigidos na relação canônica
_RELATION_FIX = {"origianl broadcaster": "original broadcaster"}

# famílias "The ... is Y" — mais específicas primeiro
_THE_TEMPLATES = [
    (re.compile(r"^The name of the current head of state (?:of|in) (?P<s>.+?) is (?P<o>.+)$"),
     "head of state"),
    (re.compile(r"^The univ(?:ersity|eristy) where (?P<s>.+?) was educated is (?P<o>.+)$"),
     "educated at"),
    (re.compile(r"^The company that produced (?P<s>.+?) is (?P<o>.+)$"), "produced by"),
    (re.compile(r"^The name of the current head of the (?P<s>.+?) government is (?P<o>.+)$"),
     "head of government"),
    (re.compile(r"^The type of music that (?P<s>.+?) plays is (?P<o>.+)$"), "music genre"),
    (re.compile(r"^The headquarters of (?P<s>.+?) is located in the city of (?P<o>.+)$"),
     "headquarters city"),
]
# genérico "The <R> of <X> is <Y>" (capital, author, director, chairperson, ...)
_THE_R_OF = re.compile(r"^The (?P<r>.+?) of (?P<s>.+?) is (?P<o>.+)$")

# famílias verbais "<X> <verbo...> <Y>" — mais específicas primeiro
_VERB_TEMPLATES = [
    (r" was born in the city of ", "born in city"),
    (r" died in the city of ", "died in city"),
    (r" worked in the city of ", "worked in city"),
    (r" was founded in the city of ", "founded in city"),
    (r" is located in the continent of ", "located in continent"),
    (r" plays the position of ", "plays position"),
    (r" speaks the language of ", "speaks language"),
    (r" was written in the language of ", "written in language"),
    (r" works in the field of ", "works in field"),
    (r" is a citizen of ", "citizen"),
    (r" is associated with ", "associated sport"),
    (r" is affiliated with ", "affiliated with"),
    (r" was created in ", "created in country"),
    (r" was founded by ", "founded by"),
    (r" was developed by ", "developed by"),
    (r" was created by ", "created by"),
    (r" was performed by ", "performed by"),
    (r" is married to ", "spouse"),
    (r" is famous for ", "famous for"),
    (r" is employed by ", "employed by"),
    (r"'s child is ", "child"),
    (r" plays ", "plays sport"),          # depois de "plays the position of"
]


# wrappers de objeto: parte do template, não do valor ("the sport of baseball")
_OBJ_WRAPPER = re.compile(
    r"^the (?:sport|country|religion|city|language|continent|field|position|company)\s+of\s+",
    re.IGNORECASE)


def _strip_wrapper(obj: str) -> str:
    return _OBJ_WRAPPER.sub("", obj).strip()


@dataclass(frozen=True)
class Fact:
    idx: int
    text: str
    subject: str
    relation: str          # "" = nenhum template casou (contado, nunca escondido)
    obj: str


def parse_fact(text: str) -> tuple[str, str, str] | None:
    """(subject, relation, object) da linha crua, ou None se nenhum template casa.

    O template termina em "." — removemos exatamente UM ponto final, preservando
    abreviações do valor ("Washington, D.C.." -> "Washington, D.C.").
    """
    body = text.strip()
    if body.endswith("."):
        body = body[:-1]
    for pattern, relation in _THE_TEMPLATES:
        match = pattern.match(body)
        if match:
            return match.group("s").strip(), relation, _strip_wrapper(match.group("o"))
    match = _THE_R_OF.match(body)
    if match:
        relation = match.group("r").strip()
        relation = _RELATION_FIX.get(relation, relation)
        return match.group("s").strip(), relation, _strip_wrapper(match.group("o"))
    for sep, relation in _VERB_TEMPLATES:
        parts = body.split(sep, 1)
        if len(parts) == 2 and parts[0] and parts[1]:
            return parts[0].strip(), relation, _strip_wrapper(parts[1])
    return None


def parse_context(context: str) -> list[Fact]:
    """Todas as linhas numeradas do contexto; relation="" quando sem template."""
    facts: list[Fact] = []
    for line in context.split("\n"):
        match = _NUM.match(line)
        if not match:
            continue
        idx, text = int(match.group(1)), match.group(2).strip()
        parsed = parse_fact(text)
        if parsed:
            facts.append(Fact(idx, text, *parsed))
        else:
            facts.append(Fact(idx, text, "", "", ""))
    return facts


def current_facts(facts: list[Fact]) -> list[Fact]:
    """Um fato por slot canônico — o de maior índice (latest-wins)."""
    latest: dict[str, Fact] = {}
    for fact in facts:
        if not fact.relation:
            continue
        key = canon.slot_key(fact.subject, fact.relation)
        held = latest.get(key)
        if held is None or fact.idx > held.idx:
            latest[key] = fact
    return list(latest.values())


def _norm(s: str) -> str:
    return canon.canon_subject(s)


def derive_gold_chain(facts: list[Fact], question: str,
                      answer: str, max_depth: int = 4) -> list[Fact] | None:
    """Cadeia gold por backward chaining sobre fatos CURRENT, ou None (abstém).

    None cobre dois casos, ambos reportáveis: resposta ausente/apenas em valor
    superseded (inconsistência do dataset) e âncora não alcançada em max_depth.
    Retorna a cadeia em ordem de leitura (âncora -> fato final).
    """
    answer_norm = _norm(answer)
    if not answer_norm:
        return None
    current = current_facts(facts)
    by_obj: dict[str, list[Fact]] = {}
    for fact in current:
        by_obj.setdefault(_norm(fact.obj), []).append(fact)

    question_lower = question.lower()
    finals = by_obj.get(answer_norm, [])
    # BFS para trás, cadeias mais curtas primeiro; determinístico por índice
    frontier: list[tuple[Fact, ...]] = [(fact,) for fact in sorted(finals, key=lambda f: f.idx)]
    for _ in range(max_depth):
        next_frontier: list[tuple[Fact, ...]] = []
        for chain in frontier:
            head = chain[0]
            if head.subject.lower() in question_lower:
                return list(chain)
            for prev in sorted(by_obj.get(_norm(head.subject), []), key=lambda f: f.idx):
                if prev not in chain:
                    next_frontier.append((prev, *chain))
        frontier = next_frontier
    return None
