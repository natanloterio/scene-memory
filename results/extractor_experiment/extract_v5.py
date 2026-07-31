#!/usr/bin/env python3
"""v5: enumeracoes e tabelas viram fatos, e a citacao nao pode ser costurada.

Escrito contra tres falhas diagnosticadas uma a uma em 2026-07-31:

- e982271f: a fonte e' "10. Revolution Hall" numa lista de locais. Nao ha
  sujeito, relacao e objeto — o modelo inventava a relacao ("popular venue") e
  era corretamente rejeitado. A v5 manda tratar o item como fato, tirando o
  sujeito da frase que abre a lista.
- dc439ea3: lista numerada de jogos; o modelo extraiu alguns itens e pulou o 7,
  que era a resposta. Falha de COBERTURA, nao de formato — dai "emit one fact
  for EVERY item, never a sample".
- 6ae235be: o modelo costurou "Lake Charles Refinery:" com "* Fluid catalytic
  cracking (FCC)", tres pedacos separados por 90 caracteres de outro assunto,
  para fabricar adjacencia. A v5 proibe explicitamente.

A regra de tabela vem de 7161e7e2, e sem promessa: preservar a tabela e' o
maximo que a extracao pode fazer ali. A resposta exige juntar "Admon e' o
Agente 1" com a celula de domingo, e essa juncao e' trabalho do leitor.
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
    "Rules:\n"
    "- `quote` MUST be copied VERBATIM from the conversation, character for "
    "character, as ONE CONTIGUOUS passage. Never stitch together pieces that sit "
    "apart in the text. It must contain `object`.\n"
    "- `object` is the SPECIFIC VALUE the fact asserts, not the topic it is "
    "about. From \"Place cucumber slices on your eyes for 10-15 minutes to "
    "reduce dark circles\", the object is \"cucumber slices\" with a duration "
    "qualifier of \"10-15 minutes\" — NOT \"dark circles\", which is what the "
    "advice is about, not what it says.\n"
    "- EVERY ITEM OF AN ENUMERATION IS A FACT, including items that are only a "
    "name. From a numbered list of venues, \"10. Revolution Hall\" yields a fact "
    "whose object is \"Revolution Hall\". Take the subject from the sentence "
    "that introduces the list, and add the item's position as a quantity "
    "qualifier. Emit one fact for EVERY item — a list of ten gives ten facts, "
    "never a sample of them.\n"
    "- EVERY CELL OF A TABLE IS A FACT. Subject is the row label, object is the "
    "cell, and the column header goes in a qualifier. Do not summarise the "
    "table in prose.\n"
    "- `qualifiers` carry every modifier in the same clause that a reader "
    "would need: kind is one of time, duration, place, participant, quantity, "
    "manner, source. Each value must appear in `quote`. Use [] if there are "
    "none. A number, a date, a title, a URL or a handle in the clause almost "
    "always belongs here if it is not already the object.\n"
    "- Extract facts stated by BOTH speakers. What the assistant recommended, "
    "named, or explained is a fact about the assistant.\n"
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
    # raw_decode em vez de find("[")..rindex("]")+json.loads: o par find/rindex
    # engole QUALQUER coisa depois do array e o json.loads morre com "Extra
    # data". O gemini-3-flash fechou uma resposta COMPLETA com "]]" e isto marcou
    # a unidade como truncada — finishReason dizia STOP. Um falso positivo de
    # truncagem custa mais que um verdadeiro: fez descartar um arm inteiro como
    # contaminado e re-medi-lo no dobro do orcamento, sem nada errado com ele.
    # raw_decode le um valor a partir de `start` e ignora o lixo posterior.
    try:
        valor, _ = json.JSONDecoder().raw_decode(text, start)
        if isinstance(valor, list):
            return [i for i in valor if isinstance(i, dict)], False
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
