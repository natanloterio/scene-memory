#!/usr/bin/env python3
"""O primeiro numero READ-SIDE da sessao: o leitor ACERTA com a memoria na mao?

Tudo medido ate aqui e' write-side — "a resposta sobreviveu na memoria?" — e a
resposta virou 43 de 44. Isso e' o teto do que o leitor pode alcancar, nao o que
ele alcanca. Por eliminacao, o gargalo agora esta aqui.

Duas escolhas de desenho:

1. O LEITOR e' o do projeto (`scene_memory/scene/answer.py`), nao um prompt novo
   meu. Trocar o leitor junto com a memoria mediria os dois de uma vez, que e' o
   confound que este experimento ja pagou caro varias vezes.

2. O CORRETOR NAO VE A MEMORIA. So' pergunta, gabarito e resposta. Vendo a
   memoria ele ficaria leniente com respostas erradas quando a memoria fosse
   ambigua — e o que se mede aqui e' o acerto da resposta, nao a desculpa dela.

Os dois criterios sao reportados lado a lado: `substring_match_relaxed`, que
sustenta todo numero publicado do projeto, e o corretor LLM. O primeiro erra 6
de 44 nos DOIS sentidos (VERTEX.md), entao sozinho ele mediria a regua.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/leitor.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.scene.answer import SYSTEM as SYSTEM_LEITOR  # noqa: E402

# Variante do leitor. O prompt do projeto termina com "Answer with ONLY the
# value, no explanation" — instrucao de concisao que, medida em 41275add, custou
# metade de uma resposta: o gabarito pedia o TITULO e o LINK do video, a
# memoria tinha os dois, e o leitor devolveu so' o titulo.
#
# A correcao NAO e' pedir para falar mais. Concisao continua sendo o certo na
# maioria das perguntas, e afrouxa-la em geral produziria explicacao onde nao se
# pede. O que muda e' uma exigencia de COMPLETUDE: continue curto, mas se a
# pergunta pede duas coisas, devolva as duas.
SYSTEM_LEITOR_COMPLETO = SYSTEM_LEITOR.replace(
    "Answer with ONLY the value, no explanation.",
    "Answer with ONLY the value, no explanation — but give EVERY part the "
    "question asks for. If it asks for a name and a link, give both; if the "
    "answer is a list, give all of its items. Short is right; incomplete is not.")

MODELO = "vertex:gemini-3-flash-preview"
CACHE_RESPOSTA = HERE / "cache-leitor"
CACHE_NOTA = HERE / "cache-corretor"

SYSTEM_CORRETOR = (
    "You grade one answer against the reference answer. Reply with ONLY a JSON "
    'object: {"certo": true|false, "porque": "<up to 12 words>"}\n'
    "\n"
    "- TRUE when the answer states the reference's key content: the same names, "
    "values, numbers. Wording, extra politeness and extra detail are fine.\n"
    "- When the reference lists SEVERAL items, the answer must give ALL of "
    "them. One of four is FALSE.\n"
    "- FALSE for a refusal, for \"I don't know\", and for an answer that names "
    "the topic without the value the reference asserts.\n"
    "- FALSE when the reference is ONE item and the answer offers several "
    "alternatives hoping one is right. Naming eight candidates is not "
    "answering, even when the correct one is among them. Measured: asked for "
    "one zombie name, an answer listing eight — with the right one inside — was "
    "graded correct, and that turned a shotgun into a point.\n"
    "- This does NOT apply when the reference itself is a list: there the "
    "answer must give all of its items.\n"
    "- You are NOT shown the memory the answer came from. Do not speculate "
    "about whether the answer was reachable — grade only what is written."
)


def _cache(pasta: Path, cliente, system: str, user: str) -> Path:
    pasta.mkdir(exist_ok=True)
    return pasta / f"{request_fingerprint(cliente, system, user)}.json"


def _chamar(pasta: Path, cliente, system: str, user: str) -> str:
    caminho = _cache(pasta, cliente, system, user)
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))["texto"]
    texto = cliente.complete(system, user)
    caminho.write_text(json.dumps({"texto": texto}, ensure_ascii=False),
                       encoding="utf-8")
    return texto


def responder(memoria: str, pergunta: str, cliente,
              system: str = SYSTEM_LEITOR) -> str:
    return _chamar(CACHE_RESPOSTA, cliente, system,
                   f"Facts:\n{memoria}\n\nQuestion: {pergunta}\nAnswer:")


def corrigir(pergunta: str, gold: str, resposta: str, cliente) -> bool | None:
    bruto = _chamar(CACHE_NOTA, cliente, SYSTEM_CORRETOR,
                    f"QUESTION:\n{pergunta}\n\nREFERENCE ANSWER:\n{gold}\n\n"
                    f"ANSWER TO GRADE:\n{resposta}\n\nJSON:")
    inicio, fim = bruto.find("{"), bruto.rfind("}")
    try:
        return bool(json.loads(bruto[inicio:fim + 1]).get("certo"))
    except (ValueError, json.JSONDecodeError):
        return None          # abstencao explicita, nunca contada como erro


def cliente_leitor(max_tokens: int = 256):
    if MODELO.startswith("vertex:"):
        import scene_memory.reader.vertex  # noqa: F401
    cli = set_token_budget(make_client(MODELO), max_tokens)
    cli.think = False
    return cli
