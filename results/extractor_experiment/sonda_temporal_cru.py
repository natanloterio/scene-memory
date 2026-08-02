#!/usr/bin/env python3
"""A rota temporal com TEXTO CRU DATADO, em vez de linha de fato datada.

O D1 ligou o raciocinio na rota temporal e rendeu +6 onde a decomposicao do teto
prometia ~14. A diferenca entre os dois: o teto raciocina sobre TEXTO CRU das
sessoes de ouro; a rota temporal raciocina sobre 2000 palavras de LINHA DE FATO
datada. Na contagem, com a MESMA evidencia, texto cru da' 84% e linha de fato
71% — treze pontos de leitura que nunca foram medidos em temporal.

O conserto de temporal nasceu como mudanca de RENDERIZACAO e por isso ficou
preso ao formato de linha. Mas o sinal de data nao depende da linha: a data vai
no cabecalho de cada SESSAO e o `Today:` no topo, exatamente como hoje.

UMA VARIAVEL contra o D1: a mesma pergunta, o mesmo leitor, o mesmo think=True
com 8192 tokens, o mesmo par de sinais de data. So' muda a FORMA da evidencia.

Previsao registrada e commitada ANTES em `previsao_temporal_cru.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_temporal_cru.py [--k=10]
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "temporal-reasoning"
TOKENS = 8192
CHARS_MAX = 400000


def memoria_crua_datada(exemplo, cru_item, k: int) -> tuple[str, bool] | None:
    """(texto, o corte mordeu?) — as k sessoes do BM25, cada uma com a sua data.

    None quando as datas nao alinham com as unidades, mesma guarda de
    `roteador.memoria_temporal`: sem alinhamento a data prefixada seria de outra
    sessao, que e' pior que nao ter data.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(
               exemplo.units, exemplo.query, min(k, len(exemplo.units)))]
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    partes = [f"Today: {hoje}"]
    for u in top:
        partes.append(f"[{datas[u.ts].split(' (')[0]}]\n{u.text}")
    texto = "\n\n".join(partes)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX


def main() -> None:
    k = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                  if a.startswith("--k=")), "10"))
    exemplos, notas, cru = carregar()
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA]

    memorias, fora, cortou = {}, 0, 0
    for q in alvos:
        r = memoria_crua_datada(exemplos[q], cru[q], k)
        if r is None:
            fora += 1
            continue
        memorias[q], mordeu = r
        cortou += mordeu
    qids = sorted(memorias)
    print(f"{CATEGORIA}: {len(qids)} perguntas, k={k}, think=True, {TOKENS} tokens"
          + (f", {fora} sem datas alinhadas FORA DA CONTA" if fora else "")
          + (f", {cortou} cortadas em {CHARS_MAX} chars" if cortou else ""))
    print(f"  palavras/memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f} "
          f"(a rota de hoje usa ~2200 de linha de fato)")

    local = threading.local()

    def cli(tokens=TOKENS, pensar=True):
        nome = f"c{tokens}{pensar}"
        if not hasattr(local, nome):
            c = set_token_budget(make_client(MODELO), tokens)
            c.think = pensar
            setattr(local, nome, c)
        return getattr(local, nome)

    with ThreadPoolExecutor(10) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: L.responder(memorias[q], str(exemplos[q].query), cli(),
                                  L.SYSTEM_LEITOR).strip(), qids)))
    vazias = sum(1 for q in qids if not respostas[q])
    if vazias:
        print(f"  AVISO: {vazias} respostas vazias")

    with ThreadPoolExecutor(10) as pool:
        avaliadas = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), respostas[q],
                                 cli(256, False)), qids))
    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}

    escada = json.loads((HERE / "resultados_escada.json").read_text(
        encoding="utf-8"))["certo"]
    d0 = sum(escada["D0"][q] for q in qids if q in escada["D0"])
    d1 = sum(escada["D1"][q] for q in qids if q in escada["D1"])
    n = len(qids)
    a = sum(certo.values())
    mt = sum(match(respostas[q], str(exemplos[q].gold_answer)) for q in qids) / n

    print(f"\n  {'configuracao':<44}{'acerto':>13}{'matcher':>10}")
    print(f"  {'D0 linha de fato datada, sem raciocinio':<44}{d0:>4}/{n} = {d0/n:>4.0%}")
    print(f"  {'D1 linha de fato datada + raciocinio':<44}{d1:>4}/{n} = {d1/n:>4.0%}")
    print(f"  {'TEXTO CRU datado + raciocinio':<44}{a:>4}/{n} = {a/n:>4.0%}"
          f"{mt:>10.0%}   vs D1 {a - d1:+d}")
    print(f"  {'teto do oraculo (V3)':<44}{124:>4}/{n} = {124/n:>4.0%}")

    print(f"\n  BARRA (previsao_temporal_cru.json, commitada antes)")
    print(f"  morre com <= 104 (+4 sobre o D1): {a} — "
          f"{'PASSA' if a > 104 else 'FALHA'}")
    print(f"  confirma forte com >= 115: {'SIM' if a >= 115 else 'nao'}")

    destino = HERE / f"resultados_temporal_cru_k{k}.json"
    destino.write_text(json.dumps(
        {"n": n, "k": k, "certo": certo, "respostas": respostas,
         "palavras": statistics.mean(len(memorias[q].split()) for q in qids),
         "matcher": mt, "D0": d0, "D1": d1}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
