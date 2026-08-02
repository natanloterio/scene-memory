#!/usr/bin/env python3
"""Raciocinio na rota de CONTAGEM — a ultima celula sem infraestrutura nova.

Hoje o raciocinio pagou em toda rota onde foi ligado sobre texto cru. A rota de
contagem ja tem o texto cru e nunca teve o raciocinio: think=False, 2048 tokens.

UMA variavel, com uma condicao acoplada e declarada: o orcamento de saida sobe
de 2048 para 8192 porque com think=True e 2048 esta bancada ja produziu 49 de
113 respostas SEM a linha ANSWER. Nao e uma variavel a mais — e a condicao para
a variavel existir, e o numero de respostas sem a linha continua sendo contado.

Previsao registrada e commitada ANTES em `previsao_contagem_racio.json`.
"""
from __future__ import annotations

import json, statistics, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import roteador as RT  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
TOKENS = 8192


def main() -> None:
    exemplos, notas, cru = carregar()
    alvos = [q for q, n in notas.items() if n["categoria"] == "multi-session"
             and AGREGACAO.search(str(exemplos[q].query))]
    memorias, cortou = {}, 0
    for q in alvos:
        t, mordeu = RT.memoria_contagem(exemplos[q])
        memorias[q] = t
        cortou += mordeu
    print(f"{len(alvos)} perguntas de contagem, texto cru top-20, think=True, "
          f"{TOKENS} tokens" + (f", {cortou} cortadas" if cortou else ""))
    print(f"  palavras/memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in alvos):.0f}")

    local = threading.local()
    def cli(tokens=TOKENS, pensar=True):
        nome = f"c{tokens}{pensar}"
        if not hasattr(local, nome):
            c = set_token_budget(make_client(MODELO), tokens); c.think = pensar
            setattr(local, nome, c)
        return getattr(local, nome)

    with ThreadPoolExecutor(8) as pool:
        brutas = list(pool.map(
            lambda q: L.responder(memorias[q], str(exemplos[q].query), cli(),
                                  SYSTEM_ENUMERAR_V2), alvos))
    pares = [extrair_resposta(b) for b in brutas]
    resp = {q: p[0] for q, p in zip(alvos, pares)}
    sem = sum(1 for p in pares if not p[1])
    if sem:
        print(f"  AVISO: {sem} respostas sem a linha ANSWER de {len(alvos)}")

    with ThreadPoolExecutor(8) as pool:
        av = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), resp[q],
                                 cli(256, False)), alvos))
    certo = {q: (a is True) for q, a in zip(alvos, av)}

    esc = json.loads((HERE / "resultados_escada.json").read_text(
        encoding="utf-8"))["certo"]["D0"]
    ctrl = sum(esc[q] for q in alvos if q in esc)
    n, a = len(alvos), sum(certo.values())
    mt = sum(match(resp[q], str(exemplos[q].gold_answer)) for q in alvos) / n
    print(f"\n  {'configuracao':<40}{'acerto':>13}{'matcher':>10}")
    print(f"  {'rota de hoje (sem raciocinio)':<40}{ctrl:>4}/{n} = {ctrl/n:>4.0%}")
    print(f"  {'COM RACIOCINIO':<40}{a:>4}/{n} = {a/n:>4.0%}{mt:>10.0%}"
          f"   {a - ctrl:+d}")
    print(f"  {'teto do oraculo (V3)':<40}{97:>4}/{n} = {97/n:>4.0%}")
    print(f"\n  BARRA (previsao_contagem_racio.json, commitada antes)")
    print(f"  morre com <= 83: {a} — {'PASSA' if a > 83 else 'FALHA'}")
    print(f"  confirma forte com >= 89: {'SIM' if a >= 89 else 'nao'}")

    (HERE / "resultados_contagem_racio.json").write_text(json.dumps(
        {"n": n, "controle": ctrl, "com_raciocinio": a, "matcher": mt,
         "sem_linha_answer": sem, "certo": certo, "respostas": resp},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_contagem_racio.json")


if __name__ == "__main__":
    main()
