#!/usr/bin/env python3
"""Enumerar antes de contar — o unico conserto que sobrou de pe'.

O oraculo (75f6c12) falsificou o escopo: com so' as sessoes que contem a
resposta, um terco do texto e zero distracao, o acerto ficou em 62% contra 64%
do controle, e a subcontagem nem se mexeu. Por eliminacao o defeito e' o
PROCEDIMENTO: o leitor responde de uma vez so' e nunca lista os itens.

DOIS BRACOS, porque a variante precisa de espaco para escrever a lista e mudar o
orcamento de saida junto com o prompt mediria as duas coisas de uma vez:

  base1024      o leitor DO PROJETO, sem tocar no prompt, com 1024 tokens de
                saida em vez de 256. Isola o orcamento.
  enumerar      o mesmo, mais a instrucao de listar antes de contar.

A SAIDA CONTINUA SENDO SO' O NUMERO. Em 8450f33 uma variante que empurrou o
leitor a listar fez o corretor aceitar oito nomes com o certo dentro — metrica
sendo jogada, nao satisfeita. Aqui a lista fica no rascunho e o que vai para o
corretor e' o que vem depois de `ANSWER:`. Se a linha nao existir, a resposta
inteira e' usada e isso e' CONTADO e reportado.

A instrucao e' CONDICIONAL: so' morde em pergunta de quantidade. As outras
seguem o caminho de sempre e a deriva nelas e' medida.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_enumerar.py
"""
from __future__ import annotations

import importlib
import json
import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import leitor as L  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from varredura_k import linhas_de  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, ORCAMENTO, TOKENS = 10, 2000, 1024
AGREGACAO = re.compile(r"\b(how many|how much|total|in all|combined|altogether|average)\b",
                       re.I)

# Substitui a ultima frase do prompt do projeto — "Answer with ONLY the value,
# no explanation." — em vez de empilhar em cima dela, para que as duas
# instrucoes nao se contradigam na mesma cabeca.
SYSTEM_ENUMERAR = SYSTEM_PROJETO.replace(
    "Answer with ONLY the value, no explanation.",
    "When the question asks HOW MANY or HOW MUCH, do not answer at once. First "
    "write one line per item that qualifies, each quoting the fact it comes "
    "from, and skip nothing that fits — an item mentioned in passing counts the "
    "same as one described at length. Then add up or count what you listed. For "
    "every other question, answer directly.\n"
    "Finish with a single last line, exactly: ANSWER: <the value>\n"
    "The value alone, no explanation. If the facts do not settle it, "
    "ANSWER: I don't know.")

# v2: SO' o procedimento. A v1 trocava a ultima frase do prompt do projeto por um
# bloco com DUAS coisas — enumerar E uma licenca explicita para dizer que nao
# sabe — e nas outras tres categorias a segunda dominou: -15 em 156, com o
# leitor se abstendo de perguntas que acertava ('Target' -> "I don't know").
# Defeito de desenho meu, nao do conserto. A v2 tira a licenca e mantem o resto
# palavra por palavra.
SYSTEM_ENUMERAR_V2 = SYSTEM_ENUMERAR.replace(
    " If the facts do not settle it, ANSWER: I don't know.", "")

VARIANTES = {"v1": SYSTEM_ENUMERAR, "v2": SYSTEM_ENUMERAR_V2}


def variante_escolhida() -> tuple[str, str]:
    nome = next((a.split("=", 1)[1] for a in sys.argv[1:]
                 if a.startswith("--variante=")), "v1")
    return nome, VARIANTES[nome]

RESPOSTA = re.compile(r"ANSWER:\s*(.+?)\s*$", re.S | re.I)


def cliente(tokens: int):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = False
    return cli


def extrair_resposta(bruto: str) -> tuple[str, bool]:
    """(o que vai ao corretor, achou a linha ANSWER?)."""
    achados = RESPOSTA.findall(bruto or "")
    if not achados:
        return (bruto or "").strip(), False
    return achados[-1].strip().split("\n")[0].strip(), True


def main() -> None:
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA]

    memorias = {}
    for qid in alvos:
        linhas = linhas_de(exemplos[qid], K, cli_ex, mod, diretorio)
        if linhas is None:
            continue
        memorias[qid] = C.selecionar(linhas, str(exemplos[qid].query), ORCAMENTO)
    qids = sorted(memorias)
    print(f"{CATEGORIA}: {len(qids)} perguntas, k={K}, orcamento={ORCAMENTO}, "
          f"tokens de saida {TOKENS}\n")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    resultados = {}
    rot, sys_enum = variante_escolhida()
    print(f"  variante do leitor: {rot}\n")
    for nome, system in (("base1024", SYSTEM_PROJETO), ("enumerar", sys_enum)):
        with ThreadPoolExecutor(16) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memorias[q], str(exemplos[q].query), _cli(), system),
                qids))
        if nome == "enumerar":
            pares = [extrair_resposta(b) for b in brutas]
            respostas = [p[0] for p in pares]
            sem_linha = sum(not p[1] for p in pares)
        else:
            respostas = [b.strip() for b in brutas]
            sem_linha = 0
        with ThreadPoolExecutor(16) as pool:
            avaliadas = list(pool.map(
                lambda t: L.corrigir(str(exemplos[t[0]].query),
                                     str(exemplos[t[0]].gold_answer), t[1], _cli()),
                list(zip(qids, respostas))))
        resultados[nome] = {
            "certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
            "respostas": dict(zip(qids, respostas)),
            "brutas": dict(zip(qids, brutas)),
            "sem_linha_answer": sem_linha,
            "palavras_saida": statistics.mean(len(b.split()) for b in brutas),
        }
        if sem_linha:
            print(f"  AVISO {nome}: {sem_linha} respostas sem a linha ANSWER, "
                  f"usada a resposta inteira")

    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{CATEGORIA}|k={K}|{ORCAMENTO}"]["por_pergunta"]
    conta = [q for q in qids if AGREGACAO.search(str(exemplos[q].query))]
    demais = [q for q in qids if q not in conta]

    def linha(nome, ids):
        c = sum(controle[q] for q in ids)
        b = sum(resultados["base1024"]["certo"][q] for q in ids)
        e = sum(resultados["enumerar"]["certo"][q] for q in ids)
        return (f"  {nome:<28} controle(256 tok) {c:>3} = {c/len(ids):>4.0%}   "
                f"base(1024) {b:>3} = {b/len(ids):>4.0%}   "
                f"enumerar {e:>3} = {e/len(ids):>4.0%}   vs base {e - b:+d}")

    print()
    print(linha(f"PRIMARIA: as {len(qids)}", qids))
    print(linha(f"de contagem ({len(conta)})", conta))
    print(linha(f"demais ({len(demais)})", demais))
    print(f"\n  palavras por resposta: base {resultados['base1024']['palavras_saida']:.0f}, "
          f"enumerar {resultados['enumerar']['palavras_saida']:.0f}")

    NUM = re.compile(r"-?\d[\d,]*\.?\d*")

    def numero(t):
        m = NUM.search(str(t).replace("$", ""))
        try:
            return float(m.group().replace(",", "").rstrip(".")) if m else None
        except ValueError:
            return None

    for nome in ("base1024", "enumerar"):
        ab = ac = 0
        for q in conta:
            if resultados[nome]["certo"][q]:
                continue
            a = numero(resultados[nome]["respostas"][q])
            g = numero(str(exemplos[q].gold_answer))
            if a is None or g is None:
                continue
            ab += a < g
            ac += a > g
        print(f"  erros de contagem em {nome:<9} {ab} abaixo, {ac} acima")

    destino = HERE / f"resultados_enumerar_{rot}.json"
    destino.write_text(json.dumps(
        {"n": len(qids),
         "base1024": {k: v for k, v in resultados["base1024"].items() if k != "brutas"},
         "enumerar": {k: v for k, v in resultados["enumerar"].items() if k != "brutas"},
         "matcher_enumerar": sum(
             match(resultados["enumerar"]["respostas"][q], str(exemplos[q].gold_answer))
             for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
