#!/usr/bin/env python3
"""Extrator de fatos com um modelo maior, medido só no write-side.

Pergunta do experimento: um extrator mais capaz preserva respostas que o
gemma4:12b (v4+a1) destrói na extração?

A métrica é deliberadamente CEGA AO LEITOR — "o gold sobrevive aos fatos
extraídos". Passar pelo leitor mudaria extrator, representação e renderizador
de uma vez, que é o confound que este projeto já pagou caro para aprender.

Duas escolhas de desenho que importam:

1. O modelo NÃO devolve offsets de caractere. Modelos erram offsets por alguns
   caracteres o tempo todo, e cada erro viraria uma rejeição espúria que parece
   alucinação na métrica. Ele devolve o trecho VERBATIM e nós localizamos com
   str.find. Mesma garantia de grounding; o modo de falha vira "citou algo que
   não existe", que é exatamente o que se quer detectar.

2. O prompt pede fatos de AMBOS os falantes. O extrator v4 congelado pega só
   fatos do usuário, e as 56 perguntas single-session-assistant eram todo o
   déficit de H1.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

SYSTEM = (
    "You extract facts from a conversation. Return ONLY a JSON array, no prose.\n"
    "Each element: {\"speaker\": \"user\"|\"assistant\", \"subject\": str, "
    "\"relation\": str, \"object\": str, \"quote\": str, "
    "\"qualifiers\": [{\"kind\": str, \"value\": str}]}\n"
    "\n"
    "THE QUOTE RULE — get this right and the rest follows:\n"
    "- `quote` is THE CLAUSE that asserts the fact: from the start of that "
    "clause to its end, cut at a comma, semicolon, colon, dash or full stop. "
    "Not the shortest fragment around `object`, and not the whole paragraph.\n"
    "- It must contain `object` AND every qualifier value you report. That is "
    "the point of taking the clause: the duration, the date, the place and the "
    "title live beside the value, and a fragment that holds only the value "
    "throws the answer away.\n"
    "- Copy it CHARACTER FOR CHARACTER. Do not fix spelling, expand "
    "abbreviations, change punctuation or collapse whitespace. A quote retyped "
    "from memory will not match; locate it and copy it.\n"
    "- If you cannot copy a clause exactly, omit that fact. A missing fact "
    "costs less than an ungrounded one.\n"
    "\n"
    "The rest:\n"
    "- `object` is a CONTIGUOUS SUBSTRING OF `quote` and is the specific value "
    "the fact asserts, not the topic it is about. From \"Place cucumber slices "
    "on your eyes for 10-15 minutes to reduce dark circles\": quote is \"Place "
    "cucumber slices on your eyes for 10-15 minutes\", object is \"cucumber "
    "slices\", duration qualifier is \"10-15 minutes\". NOT \"dark circles\", "
    "which is what the advice is about rather than what it says.\n"
    "- Never put a count, total or summary in `object` unless that exact text "
    "appears in the quote. From \"here are a few options\" the object is not "
    "\"4 options\".\n"
    "- `qualifiers`: kind is one of time, duration, place, participant, "
    "quantity, manner, source. Every value must appear inside `quote`. Use [] "
    "if the clause has none. A number, date, title or handle in the clause "
    "almost always belongs here if it is not already the object.\n"
    "- Extract facts stated by BOTH speakers. What the assistant recommended, "
    "named or explained is a fact about the assistant.\n"
    "- One fact per distinct claim. Skip pleasantries and hedging."
)


@dataclass(frozen=True)
class Extracted:
    speaker: str
    subject: str
    relation: str
    object: str
    quote: str
    start: int          # located by us, never trusted from the model
    end: int
    qualifiers: tuple[tuple[str, str], ...] = ()


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _parse(reply: str) -> tuple[list[dict], bool]:
    """(items, truncated). Salvages complete objects from a cut-off array.

    A long conversation yields more facts than `num_predict` allows, so the
    array arrives unterminated and `json.loads` fails on the whole thing.
    Returning [] there discards the entire unit SILENTLY — measured: four of
    five units in one question produced zero facts that way, which read as an
    extractor failure when it was an output-budget failure.

    So decode object by object and keep what completed. `truncated` is returned
    rather than swallowed: a caller that never sees it cannot distinguish a
    genuinely fact-free unit from a budget set too low."""
    text = reply.strip()
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("[")
    if start < 0:
        return [], False
    try:
        end = text.rindex("]")
        return [i for i in json.loads(text[start:end + 1]) if isinstance(i, dict)], False
    except (ValueError, json.JSONDecodeError):
        pass
    decoder, items, pos = json.JSONDecoder(), [], start + 1
    while pos < len(text):
        while pos < len(text) and text[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(text) or text[pos] != "{":
            break
        try:
            obj, pos = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            break                      # the cut-off tail; everything before it stands
        if isinstance(obj, dict):
            items.append(obj)
    return items, True


def build_user(text: str) -> str:
    """A entrada exata enviada ao modelo.

    Exposta porque a chave de cache e' derivada do PEDIDO REAL
    (`request_fingerprint`), e quem monta a chave precisa do mesmo texto que
    `extract_unit` envia. Duplicar a string nos dois lugares deixaria a chave
    divergir silenciosamente do pedido — o defeito que a impressao digital
    existe para eliminar.
    """
    return f"Conversation:\n{text}\n\nJSON:"


def extract_unit(text: str, client) -> tuple[list[Extracted], list[tuple[dict, str]], bool]:
    """(grounded facts, rejected with reason, output_was_truncated)."""
    reply = client.complete(SYSTEM, build_user(text))
    items, truncated = _parse(reply)
    kept: list[Extracted] = []
    rejected: list[tuple[dict, str]] = []
    for item in items:
        quote = str(item.get("quote", ""))
        obj = str(item.get("object", ""))
        if not quote or not obj:
            rejected.append((item, "missing quote or object"))
            continue
        at = text.find(quote)
        if at < 0:
            rejected.append((item, "quote not found verbatim in the source"))
            continue
        if obj.lower() not in quote.lower():
            rejected.append((item, "object not contained in its own quote"))
            continue
        quals = []
        for q in item.get("qualifiers") or []:
            if not isinstance(q, dict):
                continue
            kind, value = str(q.get("kind", "")).strip(), str(q.get("value", "")).strip()
            # A qualifier is grounded by the same rule as the object: it must
            # be in the quote. Dropping an ungrounded one is not a rejection of
            # the whole fact — the fact itself is still evidenced.
            if kind and value and value.lower() in quote.lower():
                quals.append((kind, value))
        kept.append(Extracted(
            speaker=str(item.get("speaker", "")), subject=str(item.get("subject", "")),
            relation=str(item.get("relation", "")), object=obj, quote=quote,
            start=at, end=at + len(quote), qualifiers=tuple(quals)))
    return kept, rejected, truncated


def render(facts: list[Extracted], with_qualifiers: bool = True) -> str:
    """The scene a reader would see.

    `with_qualifiers=False` reproduces the old bare-triple rendering, so the
    experiment can separate "a bigger model extracts better" from "qualifiers
    stop the answer being discarded" — two hypotheses the same run would
    otherwise confound."""
    lines = []
    for f in facts:
        quals = ("".join(f" [{k}: {v}]" for k, v in f.qualifiers)
                 if with_qualifiers else "")
        lines.append(f"{f.subject} {f.relation}: {f.object}{quals}")
    return "\n".join(lines)
