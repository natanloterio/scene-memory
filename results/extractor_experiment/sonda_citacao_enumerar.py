#!/usr/bin/env python3
"""2x2: a citacao na memoria x o enumerar no leitor, nas 113 de contagem.

Sao os dois unicos consertos da contagem que pagaram, e nunca rodaram juntos:

  citacao   (65b077e)  +5 em multi-sessao a k=10/2000 — mexe no que ESTA ESCRITO
                       na memoria: a frase que aterrou o fato, no lugar da tripla
  enumerar  (533cb77)  +3 com gatilho — mexe no PROCEDIMENTO: liste os itens,
                       depois conte

A hipotese e' que consertam perguntas diferentes. A citacao ataca a evidencia
irreconhecivel — `user noticed: numbness in my left hand [time: March 15th]` nao
e' contavel como consulta medica, e a frase de onde ela veio e'. O enumerar
ataca o leitor que responde de uma vez e nunca lista.

TODAS AS QUATRO CELULAS COM 1024 TOKENS DE SAIDA. O enumerar precisa de espaco
para escrever a lista, e deixar o orcamento de saida variar junto com o prompt
mediria as duas coisas de uma vez — o confound que a `sonda_enumerar` ja teve de
isolar com o braco `base1024`.

A SOBREPOSICAO E' MEDIDA EXPLICITAMENTE. O total sozinho nao distingue "os dois
somam" de "os dois consertam as mesmas perguntas". Quais viram de errado para
certo em cada um, e se os conjuntos sao disjuntos, decide isso sem depender de
quanto deu.

Previsao registrada e commitada ANTES em `previsao_citacao_enumerar.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_citacao_enumerar.py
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

import leitor as L  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from sonda_citacao import _selecionar_par, pares_de  # noqa: E402
from sonda_enumerar import (AGREGACAO, SYSTEM_ENUMERAR_V2, cliente,  # noqa: E402
                            extrair_resposta)

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, ORCAMENTO, TOKENS = 10, 2000, 1024


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    mem = {"tripla": {}, "citacao": {}}
    fora, linhas = 0, {"tripla": [], "citacao": []}
    for qid in alvos:
        pares = pares_de(exemplos[qid], K, cli_ex, mod, diretorio)
        if pares is None:
            fora += 1
            continue
        chaves = [c for c, _ in pares]
        citas = [c for _, c in pares]
        consulta = str(exemplos[qid].query)
        for lado, impressos in (("tripla", chaves), ("citacao", citas)):
            idx = _selecionar_par(chaves, impressos, consulta, ORCAMENTO)
            mem[lado][qid] = "\n".join(impressos[i] for i in idx)
            linhas[lado].append(len(idx))
    qids = sorted(mem["citacao"])
    print(f"{CATEGORIA}: {len(qids)} perguntas de contagem, k={K}, "
          f"orcamento={ORCAMENTO}, saida={TOKENS} tokens em TODAS as celulas"
          + (f", {fora} sem cache FORA DA CONTA" if fora else ""))
    for lado in ("tripla", "citacao"):
        print(f"  {lado:<8} linhas {statistics.mean(linhas[lado]):>4.0f}   "
              f"palavras {statistics.mean(len(mem[lado][q].split()) for q in qids):>5.0f}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    saida = {}
    for memoria in ("tripla", "citacao"):
        for leitor, system in (("projeto", SYSTEM_PROJETO),
                               ("enumerar_v2", SYSTEM_ENUMERAR_V2)):
            with ThreadPoolExecutor(16) as pool:
                brutas = list(pool.map(
                    lambda q: L.responder(mem[memoria][q], str(exemplos[q].query),
                                          _cli(), system), qids))
            if leitor == "enumerar_v2":
                pares_r = [extrair_resposta(b) for b in brutas]
                respostas = [p[0] for p in pares_r]
                sem_linha = sum(1 for p in pares_r if not p[1])
            else:
                respostas = [b.strip() for b in brutas]
                sem_linha = 0
            with ThreadPoolExecutor(16) as pool:
                avaliadas = list(pool.map(
                    lambda t: L.corrigir(str(exemplos[t[0]].query),
                                         str(exemplos[t[0]].gold_answer), t[1],
                                         _cli()),
                    list(zip(qids, respostas))))
            if sem_linha:
                print(f"  AVISO {memoria}+{leitor}: {sem_linha} respostas sem a "
                      f"linha ANSWER")
            saida[f"{memoria}|{leitor}"] = {
                "certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
                "respostas": dict(zip(qids, respostas)),
                "sem_linha_answer": sem_linha,
                "matcher": sum(match(r, str(exemplos[q].gold_answer))
                               for q, r in zip(qids, respostas)) / len(qids),
            }

    n = len(qids)
    print(f"\n  {'memoria':<10}{'leitor':<14}{'acerto':>13}{'matcher':>10}")
    for chave in ("tripla|projeto", "tripla|enumerar_v2",
                  "citacao|projeto", "citacao|enumerar_v2"):
        m, r = chave.split("|")
        c = sum(saida[chave]["certo"].values())
        print(f"  {m:<10}{r:<14}{c:>4}/{n} = {c/n:>4.0%}"
              f"{saida[chave]['matcher']:>10.0%}")

    base = sum(saida["tripla|projeto"]["certo"].values())
    so_cit = sum(saida["citacao|projeto"]["certo"].values())
    so_enu = sum(saida["tripla|enumerar_v2"]["certo"].values())
    ambos = sum(saida["citacao|enumerar_v2"]["certo"].values())
    melhor_unico = max(so_cit, so_enu)
    print(f"\n  so' a citacao   {so_cit - base:+d}")
    print(f"  so' o enumerar  {so_enu - base:+d}")
    print(f"  os dois         {ambos - base:+d}   "
          f"(soma dos separados: {so_cit + so_enu - 2 * base:+d})")

    # A SOBREPOSICAO — o que o total nao distingue.
    b = saida["tripla|projeto"]["certo"]
    vc = {q for q in qids if saida["citacao|projeto"]["certo"][q] and not b[q]}
    ve = {q for q in qids if saida["tripla|enumerar_v2"]["certo"][q] and not b[q]}
    print(f"\n  perguntas que SO' a citacao conserta:  {len(vc - ve):>3}")
    print(f"  perguntas que SO' o enumerar conserta: {len(ve - vc):>3}")
    print(f"  as duas consertam as mesmas:           {len(vc & ve):>3}")
    print(f"  quebradas pela citacao: {len([q for q in qids if b[q] and not saida['citacao|projeto']['certo'][q]])}"
          f"   pelo enumerar: {len([q for q in qids if b[q] and not saida['tripla|enumerar_v2']['certo'][q]])}")

    print(f"\n  BARRA (previsao_citacao_enumerar.json, commitada antes)")
    print(f"  os dois ({ambos}) contra a melhor celula unica ({melhor_unico}): "
          f"{ambos - melhor_unico:+d}, precisa de >= +3 — "
          f"{'PASSA' if ambos - melhor_unico >= 3 else 'FALHA'}")

    NUM = re.compile(r"-?\d[\d,]*\.?\d*")

    def numero(t):
        m = NUM.search(str(t).replace("$", ""))
        try:
            return float(m.group().replace(",", "").rstrip(".")) if m else None
        except ValueError:
            return None

    ab = ac = 0
    for q in qids:
        if saida["citacao|enumerar_v2"]["certo"][q]:
            continue
        a = numero(saida["citacao|enumerar_v2"]["respostas"][q])
        g = numero(str(exemplos[q].gold_answer))
        if a is None or g is None:
            continue
        ab += a < g
        ac += a > g
    print(f"\n  erros da celula dos dois: {ab} abaixo, {ac} acima "
          f"({ab/max(ab+ac,1):.0%} abaixo; no controle era 69%)")

    destino = HERE / "resultados_citacao_enumerar.json"
    destino.write_text(json.dumps(
        {"n": n, "so_citacao": sorted(vc - ve), "so_enumerar": sorted(ve - vc),
         "as_duas": sorted(vc & ve), **saida}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
