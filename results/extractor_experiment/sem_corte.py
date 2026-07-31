#!/usr/bin/env python3
"""E se o leitor recebesse TODAS as linhas, sem o corte de 600 palavras?

A pergunta e' do usuario e ela derruba a explicacao do caso 078150f1: se nada
e' descartado, `user raised: $250` chega ao leitor e a conta fecha. Vale para as
133?

O corte de 600 nao e' invencao do benchmark — `FactStore.recall(query,
budget_tokens)` rankeia e corta do mesmo jeito, sem nenhum condensador no meio.
O unico modelo depois da recuperacao e' o leitor, e ele recebe o que sobrou. Mas
600 foi uma ESCOLHA, herdada da curva de orcamento, e nunca foi testada em
multi-sessao. Aqui ela vira variavel.

Tres cortes lado a lado, mesmo extrator, mesma busca, mesmo leitor, mesmo
corretor. So' o orcamento muda.

Uso: .../sem_corte.py [categoria]
"""
from __future__ import annotations

import collections
import importlib
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from pureza_memoria import linhas_com_origem  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

ORCAMENTOS = (600, 2000, None)          # None = tudo, sem corte
CATEGORIA = sys.argv[1] if len(sys.argv) > 1 else "multi-session"


def main() -> None:
    exemplos, notas, _ = carregar()
    cli = cliente_de("vertex:gemini-3-flash-preview", 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA]
    memorias: dict[int | None, dict[str, str]] = {b: {} for b in ORCAMENTOS}
    tamanhos = []
    for qid in alvos:
        pares, _ = linhas_com_origem(exemplos[qid], cli, mod, diretorio)
        if pares is None:
            continue
        linhas = [linha for linha, _ in pares]
        tamanhos.append(len(" ".join(linhas).split()))
        for b in ORCAMENTOS:
            memorias[b][qid] = ("\n".join(linhas) if b is None
                                else C.selecionar(linhas, str(exemplos[qid].query), b))

    print(f"{CATEGORIA}: {len(tamanhos)} perguntas")
    print(f"memoria inteira, sem corte: mediana {statistics.median(tamanhos):.0f} "
          f"palavras, max {max(tamanhos)}\n")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    print(f"{'orcamento':<14}{'palavras':>10}{'matcher':>10}{'corretor':>10}")
    for b in ORCAMENTOS:
        qids = list(memorias[b])
        with ThreadPoolExecutor(16) as pool:
            respostas = list(pool.map(
                lambda q: responder(memorias[b][q], str(exemplos[q].query), _cli()),
                qids))
        with ThreadPoolExecutor(16) as pool:
            avaliadas = list(pool.map(
                lambda t: corrigir(str(exemplos[t[0]].query),
                                   str(exemplos[t[0]].gold_answer), t[1], _cli()),
                list(zip(qids, respostas))))
        n = len(qids)
        lex = sum(match(r, str(exemplos[q].gold_answer))
                  for q, r in zip(qids, respostas))
        llm = sum(x is True for x in avaliadas)
        pal = statistics.mean(len(memorias[b][q].split()) for q in qids)
        rot = "sem corte" if b is None else str(b)
        print(f"{rot:<14}{pal:>10.0f}{lex/n:>9.0%}{llm/n:>9.0%}")


if __name__ == "__main__":
    main()
