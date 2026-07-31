"""The write-time gate: a fact must be recoverable from the source it cites.

Deliberately deterministic and model-free. A candidate that fails is REJECTED
rather than stored with a warning — leniency can be added later if measured
rejection rates prove impractical, but it cannot be taken back once callers
depend on it.

This module owns its own `normalize`. It must NOT import the eval matcher:
letting a scorer shape the store is the mistake this design exists to undo.
"""
from __future__ import annotations

import re

from .extract import Candidate
from .types import TextTurn

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return " ".join(_PUNCT.sub(" ", str(text).lower()).split())


def validate(candidate: Candidate, turn: TextTurn) -> str | None:
    """None when the candidate is grounded, else why it was rejected."""
    span = candidate.span
    if span is None:
        return "no span: a candidate extracted from text must cite one"
    if span.source_id != turn.id:
        return f"span source {span.source_id!r} does not match turn {turn.id!r}"
    if not 0 <= span.start < span.end <= len(turn.text):
        return f"span offsets {span.start}:{span.end} outside the source text"
    if turn.text[span.start:span.end] != span.text:
        return "span text does not match the source at those offsets"
    object_words = normalize(candidate.object).split()
    if not object_words:
        return "empty object"
    if not _contains_sequence(normalize(span.text).split(), object_words):
        return "object is not recoverable from its span"
    nomeado = _nome_inventado(candidate.subject, turn.text)
    if nomeado:
        return (f"subject names {nomeado!r}, which does not appear in the source: "
                f"a fact cannot be ABOUT an entity the source never mentions")
    return None


# Um nome: CamelCase, SIGLA, com_underscore, ou sigla com digito/hifen. Deixa de
# fora palavra comum, inclusive capitalizada em inicio de frase — e' proposital.
_NOME = re.compile(r"\b(?:[A-Z][a-z]*[A-Z][A-Za-z]*|[A-Za-z]+_[A-Za-z_]+"
                   r"|[A-Z]{2,}[\w\-]*)\b")


def _nome_inventado(subject: str, fonte: str) -> str | None:
    """O primeiro nome próprio do sujeito que não existe na fonte, ou None.

    Por que o sujeito não é validado como o objeto: ele quase nunca é verbatim.
    Medido em 2026-07-31 sobre 23 mil fatos de três extratores — 1.448 sujeitos
    não aparecem literalmente na fonte, e a amostra é dominada por PARÁFRASE
    legítima: "user's sister", "omelette cooking", "the user and his friend".
    Exigir o sujeito na fonte rejeitaria fatos bons em massa.

    O que escapava era outra coisa. Nos mesmos 1.448, exatamente UM inventava um
    nome próprio: `SIAC_GEE`, sujeito de um fato cujo `quote` e `object` estavam
    perfeitamente aterrados. O nome atravessou porque nada olhava para o
    sujeito, e virou fato com cara de autoridade na cena renderizada.

    Então a regra mira o que falhou: o sujeito pode ser reformulado à vontade,
    mas não pode ESTREAR um nome. Paráfrase passa; entidade nova não.
    """
    if not subject:
        return None
    minuscula = fonte.lower()
    for token in _NOME.findall(subject):
        if token.lower() not in minuscula:
            return token
    return None


def _contains_sequence(haystack: list[str], needle: list[str]) -> bool:
    """Whole-word containment: `needle` must appear as a contiguous run of
    words in `haystack`.

    NOT a character substring test. Raw `in` on the joined strings matches
    across word boundaries, so the span "engineer" would ground a hallucinated
    object of "gin", "nee" or "e" — verified by execution during review. That
    defeats the point of the module and deflates the rejection-rate metric
    exactly where short or truncated values are the failure mode."""
    if not needle:
        return False
    span = len(needle)
    return any(haystack[i:i + span] == needle
               for i in range(len(haystack) - span + 1))
