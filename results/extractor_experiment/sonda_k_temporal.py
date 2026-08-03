#!/usr/bin/env python3
"""O K da rota TEMPORAL — o item 2 do handoff anterior, finalmente medido.

DUAS COISAS QUE SO' FICARAM LADO A LADO HOJE:

  1. Dos 19 erros de temporal, SEIS sao "entidade errada" — o leitor escolhe o
     museu errado, a companhia aerea errada, o evento errado. O oraculo acerta
     as seis.
  2. O oraculo le 5.207 palavras. O sistema le ~35 mil.

A diferenca entre eles nao e' so' qualidade de selecao: e' VOLUME. E volume
nunca foi medido nesta rota — o joelho da curva so' tem medida na contagem, onde
k=5 rendeu 76% por 10 mil palavras, 3,4x mais barato.

UMA VARIAVEL: k. Tres celulas nas mesmas 129 perguntas da rota, tudo o mais
identico byte a byte. O k=20 e' o controle de hoje e ja' esta em cache.

CONFUNDIMENTO DECLARADO ANTES: k menor corta cobertura E volume ao mesmo tempo.
Se k=10 vencer, isso nao prova que volume atrapalha — prova que o ponto de
operacao esta errado, que ja' e' util.

Previsao registrada e commitada ANTES em `previsao_k_temporal.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_k_temporal.py
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

ROTA = "temporal"
TOKENS = 8192
KS = tuple(int(a.split('=', 1)[1]) for a in sys.argv[1:]
           if a.startswith("--k=")) or (5, 10, 20)

# O teto de contexto DESTA sonda, e nao o de sistema.py. Na primeira rodada de
# k alto o corte de 400 mil caracteres mordeu 126 das 129 memorias em k=40 e as
# 129 em acervo inteiro — as duas celulas colapsaram na MESMA memoria truncada
# (64 070 e 64 141 palavras) e deram o mesmo numero. A celula "acervo inteiro"
# nao mediu acervo inteiro. 700 mil caracteres cobrem as ~79 mil palavras da
# maior base sem cortar, e continuam muito abaixo do contexto do modelo.
CHARS_MAX = 700000
CONTROLE = 114


def memoria_k(exemplo, cru_item, k: int) -> str | None:
    """A memoria temporal de hoje com k trocado, e SO' o k trocado."""
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    por_id = {u.id: u for u in exemplo.units}
    # k=0 significa o ACERVO INTEIRO, na ordem do BM25. O min() ja' faria isso
    # com um k grande, mas nomear o caso deixa a celula explicita no resultado.
    quantas = len(exemplo.units) if k == 0 else min(k, len(exemplo.units))
    top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, quantas)]
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    texto = "\n\n".join(
        [f"Today: {hoje}"]
        + [f"[{datas[u.ts].split(' (')[0]}]\n{u.text}" for u in top])
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    alvos = sorted(q for q, r in pub["rotas"].items() if r == ROTA)
    print(f"rota {ROTA}: {len(alvos)} perguntas, controle k=20 = {CONTROLE}")

    cli = S.cliente(TOKENS, True)
    juiz = S.cliente(256, False)
    saida = {}
    for k in KS:
        montadas = {q: m for q in alvos
                    if (m := memoria_k(exemplos[q], cru[q], k)) is not None}
        memorias = {q: m[0] for q, m in montadas.items()}
        cortadas = sum(1 for m in montadas.values() if m[1])
        qids = sorted(memorias)
        with ThreadPoolExecutor(12) as pool:
            respostas = dict(zip(qids, pool.map(
                lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                       SYSTEM_PROJETO) or "").strip(), qids)))
        with ThreadPoolExecutor(12) as pool:
            certo = dict(zip(qids, pool.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        for q in alvos:
            certo.setdefault(q, False)
        acerto = sum(certo.values())
        vazias = sum(1 for r in respostas.values() if not r)
        pal = statistics.mean(len(memorias[q].split()) for q in qids)
        rotulo = "acervo" if k == 0 else str(k)
        print(f"  k={rotulo:<7}{acerto:>5}/{len(alvos)}  {acerto/len(alvos):>4.0%}"
              f"   {acerto-CONTROLE:+d} vs controle   {pal:>7.0f} palavras"
              f"   cortadas {cortadas}, vazias {vazias}")
        saida[f"k{k}"] = {"acerto": acerto, "n": len(alvos),
                          "palavras": round(pal), "cortadas": cortadas,
                          "vazias": vazias, "certo": certo,
                          "respostas": respostas}

    melhor = max(KS, key=lambda k: saida[f"k{k}"]["acerto"])
    ganho = saida[f"k{melhor}"]["acerto"] - CONTROLE
    print(f"\n  melhor k={melhor} com {ganho:+d}")
    print("  " + ("MORRE: nenhum k bate 114 por 3 ou mais" if ganho < 3 else "PAGA"))

    n = collections.Counter()
    for q in alvos:
        n[notas[q]["categoria"]] += 1
    print(f"\n{'categoria (dentro da rota)':<30}" + "".join(f"{'k'+str(k):>7}" for k in KS))
    for cat in sorted(n):
        linha = "".join(f"{sum(saida[f'k{k}']['certo'][q] for q in alvos if notas[q]['categoria']==cat):>7}" for k in KS)
        print(f"{cat:<30}{linha}   de {n[cat]}")

    # FUNDE em vez de sobrescrever. Esta sonda rodou tres vezes — (5,10,20),
    # depois --k=40 --k=0, depois --k=0 — e cada rodada APAGOU as celulas
    # anteriores. As notas por pergunta de k=5 e k=10 se perderam; sobreviveram
    # so' os totais impressos no commit 811de8a. E' o mesmo defeito que ja' foi
    # consertado em sonda_acervo_rotas.py e que aqui passou batido: um resultado
    # que some porque a rodada seguinte foi menor.
    destino = HERE / "resultados_k_temporal.json"
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps({**anterior, "controle": CONTROLE, **saida},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
