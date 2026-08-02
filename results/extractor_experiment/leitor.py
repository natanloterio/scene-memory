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

# O CORRETOR V1, CONGELADO. Nao e' mais usado para corrigir: fica aqui porque a
# chave do cache-corretor deriva do pedido real, e o pedido inclui este texto.
# Apagar a string apagaria o acesso as 2352 notas ja' pagas — e com elas a
# possibilidade de reproduzir qualquer numero publicado antes de 2026-08-02.
SYSTEM_CORRETOR_V1 = (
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

# O CORRETOR V2, CONGELADO. Mesma razao da V1: a chave do cache-corretor deriva
# do pedido real, e apagar esta string apagaria o acesso as 1561 notas ja' pagas
# com ela — e com elas a reprodutibilidade da tabela antes/depois de d81ef52.
#
# NAO E' MAIS USADO PARA CORRIGIR. Ele consertou dois furos de verdade e abriu
# um terceiro maior; o diagnostico esta em resultados_corretor_pergunta.json e o
# conserto e' a V3 logo abaixo.
#
# UMA variavel muda em relacao a V1: a CHAVE do interruptor.
#
# A V1 decidia pela forma do GABARITO — "isto nao vale quando o gabarito e' uma
# lista". Duas consequencias medidas nesta base, ANTES de qualquer chamada nova:
#
#   1. Um gabarito longo de preferencia parece uma lista, entao a regra
#      anti-espingarda desligava. Resultado: 24 gradings de
#      single-session-preference com cara de espingarda foram aceitos. Caso
#      real: "Any suggestions?" para coquetel, gabarito falando do ESTILO de
#      resposta que o usuario prefere, resposta despejando seis coqueteis —
#      aceita.
#
#   2. Um gabarito de contagem que enumera o que contou tambem parece uma
#      lista, e ai' entrava a exigencia "o gabarito lista varios, a resposta
#      precisa dar TODOS". Resultado: a contagem CERTA era recusada. Em 17
#      gradings o numero da resposta e' exatamente o do gabarito e a nota e'
#      FALSO — "I attended three weddings. The couples were Rachel and Mike,
#      Emily and Sarah, and Jen and Tom." contra a resposta "3".
#
# Os dois furos sao o MESMO defeito visto de dois lados: a forma do gabarito nao
# diz quantas coisas foram pedidas. Quem diz e' a pergunta. Por isso os dois
# bullets que chaveavam no gabarito mudam juntos — mover so' um produziria um
# corretor que julga espingarda pela pergunta e completude pelo gabarito, o que
# e' incoerente por construcao, nao "uma variavel a menos".
SYSTEM_CORRETOR_V2 = (
    "You grade one answer against the reference answer. Reply with ONLY a JSON "
    'object: {"certo": true|false, "porque": "<up to 12 words>"}\n'
    "\n"
    "- TRUE when the answer states the reference's key content: the same names, "
    "values, numbers. Wording, extra politeness and extra detail are fine.\n"
    "- FALSE for a refusal, for \"I don't know\", and for an answer that names "
    "the topic without the value the reference asserts.\n"
    "- FIRST read the QUESTION and decide what it asks for: ONE value (one "
    "name, one number, one date, one choice), or SEVERAL things (a list, or "
    "advice and a recommendation). Decide this from the QUESTION alone. The "
    "shape of the reference does NOT decide it: a reference may spell out its "
    "reasoning, or enumerate the items it counted, and still be answering a "
    "question that asked for a single value.\n"
    "- QUESTION ASKS FOR ONE VALUE: the answer must give that value, and only "
    "that value is required. An answer that offers several alternatives hoping "
    "one is right is FALSE. Naming eight candidates is not answering, even "
    "when the correct one is among them. Measured: asked for one zombie name, "
    "an answer listing eight — with the right one inside — was graded correct, "
    "and that turned a shotgun into a point. A long or detailed reference does "
    "not license a shotgun. And the other way round: when the question asks "
    "HOW MANY and the reference gives the number and then enumerates the "
    "items, the number alone is TRUE — the question did not ask for the "
    "items.\n"
    "- QUESTION ASKS FOR SEVERAL THINGS: judge the content, and do not call "
    "several options a shotgun here. When the question asks for a list and the "
    "reference lists SEVERAL items, the answer must give ALL of them — one of "
    "four is FALSE. When the question asks for advice or a recommendation, "
    "grade whether the substance of the answer matches the substance of the "
    "reference.\n"
    "- You are NOT shown the memory the answer came from. Do not speculate "
    "about whether the answer was reachable — grade only what is written."
)

# O CORRETOR V3 — o que corrige hoje. Mantem a chave da V2 e fecha o furo dela.
#
# A V2 virou 131 gradings para VERDADEIRO contra 5 para FALSO. Isso nao e' uma
# regua re-chaveada, e' uma regua solta, e o vazamento tem UM endereco: o ramo
# de "varias coisas" dizia, com todas as letras, "do not call several options a
# shotgun here". Como TODA pergunta de preferencia e' pedido de recomendacao,
# aquela frase apagou a regra anti-espingarda para a categoria inteira — nove
# categorias despejadas contra um gabarito que pedia um genero especifico foram
# aceitas. E "grade whether the substance matches" abriu a segunda porta: o juiz
# passou a completar de conhecimento de mundo o que a resposta nao dizia.
#
# O que a V2 consertou VEM JUNTO e fica: contagem (56 F->V, zero V->F) e recusa
# contra gabarito de abstencao (28/43 -> 41/43). Os dois sao a mesma mudanca —
# parar de decidir completude pela forma do gabarito — e nao sao separaveis.
#
# Duas restricoes voltam. Pedir varias coisas alarga o que conta como COMPLETO;
# nunca abaixa o que conta como COMPROMETIDO. E o juiz nao credita conteudo que
# a resposta nao afirma.
SYSTEM_CORRETOR = (
    "You grade one answer against the reference answer. Reply with ONLY a JSON "
    'object: {"certo": true|false, "porque": "<up to 12 words>"}\n'
    "\n"
    "- TRUE when the answer states the reference's key content: the same names, "
    "values, numbers. Wording, extra politeness and extra detail are fine.\n"
    "- FALSE for a refusal, for \"I don't know\", and for an answer that names "
    "the topic without the value the reference asserts.\n"
    "- FIRST read the QUESTION and decide what it asks for: ONE value (one "
    "name, one number, one date, one choice), or SEVERAL things (a list, or "
    "advice and a recommendation). Decide this from the QUESTION alone. The "
    "shape of the reference does NOT decide it: a reference may spell out its "
    "reasoning, or enumerate the items it counted, and still be answering a "
    "question that asked for a single value.\n"
    "- QUESTION ASKS FOR ONE VALUE: the answer must give that value, and only "
    "that value is required. An answer that offers several alternatives hoping "
    "one is right is FALSE. Naming eight candidates is not answering, even "
    "when the correct one is among them. Measured: asked for one zombie name, "
    "an answer listing eight — with the right one inside — was graded correct, "
    "and that turned a shotgun into a point. A long or detailed reference does "
    "not license a shotgun. And the other way round: when the question asks "
    "HOW MANY and the reference gives the number and then enumerates the "
    "items, the number alone is TRUE — the question did not ask for the "
    "items.\n"
    "- QUESTION ASKS FOR SEVERAL THINGS: the answer must still COMMIT to the "
    "specific content the reference names. When the question asks for a list "
    "and the reference lists SEVERAL items, the answer must give ALL of them — "
    "one of four is FALSE. When the question asks for advice or a "
    "recommendation, the answer is TRUE only when it names what the reference "
    "names: the same ingredient, the same object, the same earlier detail. A "
    "broad spread of candidates is STILL a shotgun here. Measured: nine "
    "categories of listening material, against a reference asking for a "
    "specific genre, was graded correct. Asking for several things widens what "
    "counts as COMPLETE; it never lowers what counts as COMMITTED.\n"
    "- GRADE ONLY WHAT IS WRITTEN. Never credit the answer with content it "
    "does not state, and never supply that content from your own knowledge of "
    "the world. Measured: a dish was graded correct because the grader knew "
    "the recipe \"usually\" contains the ingredient the reference asked for — "
    "the answer never said it. And when the reference asks for things SIMILAR "
    "to X, naming X itself is FALSE.\n"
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


def user_leitor(memoria: str, pergunta: str) -> str:
    """A mensagem do leitor, montada num lugar so'.

    Mesma razao de `user_corretor`: a chave do cache vem do pedido real, e
    quem precisa saber se uma pergunta ja' esta em cache tem de derivar o
    caminho DESTE texto. Montar a string num segundo lugar e' exatamente como
    se le o cache errado em silencio.
    """
    return f"Facts:\n{memoria}\n\nQuestion: {pergunta}\nAnswer:"


def responder(memoria: str, pergunta: str, cliente,
              system: str = SYSTEM_LEITOR) -> str:
    return _chamar(CACHE_RESPOSTA, cliente, system, user_leitor(memoria, pergunta))


def user_corretor(pergunta: str, gold: str, resposta: str) -> str:
    """A mensagem do corretor, montada num lugar so'.

    A chave do cache vem do pedido real; montar este texto em dois lugares e'
    exatamente como se le o cache errado em silencio.
    """
    return (f"QUESTION:\n{pergunta}\n\nREFERENCE ANSWER:\n{gold}\n\n"
            f"ANSWER TO GRADE:\n{resposta}\n\nJSON:")


def nota_de(bruto: str) -> bool | None:
    inicio, fim = bruto.find("{"), bruto.rfind("}")
    try:
        return bool(json.loads(bruto[inicio:fim + 1]).get("certo"))
    except (ValueError, json.JSONDecodeError):
        return None          # abstencao explicita, nunca contada como erro


def corrigir(pergunta: str, gold: str, resposta: str, cliente,
             system: str = SYSTEM_CORRETOR) -> bool | None:
    return nota_de(_chamar(CACHE_NOTA, cliente, system,
                           user_corretor(pergunta, gold, resposta)))


def cliente_leitor(max_tokens: int = 256):
    if MODELO.startswith("vertex:"):
        import scene_memory.reader.vertex  # noqa: F401
    cli = set_token_budget(make_client(MODELO), max_tokens)
    cli.think = False
    return cli
