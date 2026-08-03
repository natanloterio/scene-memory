#!/usr/bin/env python3
"""O BM25 ja' acha as sessoes de ouro das 17? ZERO CHAMADA DE MODELO.

POR QUE ISTO VEM ANTES DO MAP. O braco do censo aposta que escolher sessoes e'
o gargalo. Se um ranqueador de 1990 ja' poe as sessoes de ouro no topo, escolher
nao e' o gargalo — a informacao certa ja' estava na frente do leitor.

ESTA SONDA JA' FOI LIDA ERRADO, POR MIM, E A CORRECAO ESTA AQUI EM CIMA PARA
NINGUEM REPETIR. A primeira versao rodou SO' nas 17, achou "mediana da posicao
de uma sessao de ouro = 1" e eu conclui que o BM25 resolve o achar. Faltava o
grupo de controle. Com ele:

    grupo                    n    1a de ouro   ULTIMA   completo top-5
    as 17 erradas           17         0          4          53%
    as outras de temporal  116         0          1          77%
    todas as 422           422         0          1          79%

A mediana da PRIMEIRA de ouro e' 0 em TODO grupo — e' a linha de base do
benchmark, nao uma propriedade dos erros. Quem discrimina e' a ULTIMA sessao de
ouro (4 contra 1) e a cobertura COMPLETA (53% contra 79%). Nas erradas o ouro
esta mais ESPALHADO, o que pede MAIS k e nao menos — o contrario do que eu
escrevi. A conclusao que sobrevive nao vem daqui: e' que o oraculo le' 5.207
palavras e acerta 9 onde o top-20 le' as mesmas sessoes mais 18 e acerta 0.

Este numero e' o mesmo que `recall_k.py` mede, mas na POPULACAO das 17 — que e'
onde a decisao esta.

Uso: /home/loterio/anaconda3/bin/python3 .../auditar_recall_ouro.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

KS = (1, 3, 5, 10, 20)


def posicoes_do_ouro(exemplo, cru_item) -> list[int]:
    """Onde cada sessao de ouro cai no ranking BM25 (0 = primeira)."""
    ouro = set(cru_item.get("answer_session_ids") or [])
    ordem = [r.unit_id for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, len(exemplo.units))]
    por_id = {u.id: u for u in exemplo.units}
    return [p for p, uid in enumerate(ordem) if por_id[uid].session_id in ouro]


def grupos(exemplos, notas, cru, tipos):
    """As 17 CONTRA um grupo de controle. Sem isso a sonda mede a base.

    CORRECAO DE UM ERRO DESTA SONDA. A primeira versao mediu a posicao do ouro
    SO' nas 17 e leu "mediana 1" como propriedade dos erros. Nao e': a mediana
    da PRIMEIRA sessao de ouro e' ~0 em qualquer recorte do benchmark, inclusive
    nas que o sistema acerta. O que discrimina e' a posicao da ULTIMA sessao de
    ouro e a cobertura COMPLETA dentro do k — e por ali as erradas sao PIORES,
    o que aponta para MAIS k, nao menos.
    """
    todas = sorted(notas)
    return {"as 17 erradas": list(tipos),
            "as outras de temporal": [q for q in todas
                                      if notas[q]["categoria"] == "temporal-reasoning"
                                      and q not in tipos],
            "todas as 422": todas}


def main() -> None:
    exemplos, notas, cru = carregar()
    d = json.loads((HERE / "resultados_diagnostico_deficit.json").read_text(
        encoding="utf-8"))["temporal"]["erradas"]
    tipos = {e["id"]: e["tipo"] for e in d}
    teto = json.loads((HERE / "resultados_teto_oficial.json").read_text(
        encoding="utf-8"))["temporal-reasoning"]["cru_pensando"]["certo"]

    pos = {q: posicoes_do_ouro(exemplos[q], cru[q]) for q in tipos}
    print(f"{'pergunta':<22}{'tipo':<14}{'oraculo':>8}{'posicoes do ouro no BM25':>28}"
          f"{'  de'}")
    for q in sorted(tipos, key=lambda x: tipos[x]):
        n = len(exemplos[q].units)
        print(f"{q:<22}{tipos[q]:<14}{str(bool(teto.get(q))):>8}"
              f"{str(pos[q]):>28}   {n}")

    print(f"\n{'k':<6}{'ouro completo':>16}{'ao menos 1':>13}")
    for k in KS:
        cheio = sum(1 for q in pos if pos[q] and max(pos[q]) < k)
        um = sum(1 for q in pos if pos[q] and min(pos[q]) < k)
        print(f"{k:<6}{cheio:>9}/{len(pos):<6}{um:>8}/{len(pos):<4}")

    todas = [p for q in pos for p in pos[q]]
    print(f"\nmediana da posicao de uma sessao de ouro: "
          f"{statistics.median(todas):.0f}")
    print(f"pior posicao vista: {max(todas)}")
    sem = [q for q in pos if not pos[q]]
    if sem:
        print(f"sem sessao de ouro alinhada: {sem}")

    # ------------------------------------------------ o grupo de controle
    print(f"\n{'grupo':<26}{'n':>5}{'1a de ouro':>12}{'ULTIMA':>9}"
          f"{'completo top-5':>16}{'completo top-20':>17}")
    comparacao = {}
    for nome, alvos in grupos(exemplos, notas, cru, tipos).items():
        p = {q: posicoes_do_ouro(exemplos[q], cru[q]) for q in alvos}
        p = {q: v for q, v in p.items() if v}
        pri = statistics.median(min(v) for v in p.values())
        ult = statistics.median(max(v) for v in p.values())
        c5 = sum(1 for v in p.values() if max(v) < 5) / len(p)
        c20 = sum(1 for v in p.values() if max(v) < 20) / len(p)
        print(f"{nome:<26}{len(p):>5}{pri:>12.0f}{ult:>9.0f}"
              f"{c5:>15.0%}{c20:>16.0%}")
        comparacao[nome] = {"n": len(p), "primeira_mediana": pri,
                            "ultima_mediana": ult, "completo_top5": round(c5, 3),
                            "completo_top20": round(c20, 3)}
    print("\nA mediana da PRIMEIRA de ouro e' a mesma em todo grupo — e' a "
          "linha de base do BM25 neste benchmark, nao uma propriedade dos "
          "erros. Quem discrimina e' a ULTIMA e a cobertura completa, e por "
          "ali as erradas pedem MAIS k, nao menos.")

    destino = HERE / "resultados_recall_ouro_17.json"
    destino.write_text(json.dumps(
        {"posicoes": pos, "tipos": tipos,
         "por_k": {str(k): {
             "ouro_completo": sum(1 for q in pos if pos[q] and max(pos[q]) < k),
             "ao_menos_um": sum(1 for q in pos if pos[q] and min(pos[q]) < k)}
             for k in KS},
         "mediana_posicao": statistics.median(todas), "n": len(pos),
         "comparacao_com_controle": comparacao,
         "correcao": "a primeira versao mediu so' as 17 e leu a mediana da "
                     "PRIMEIRA sessao de ouro como propriedade dos erros. "
                     "Ela e' a mesma em todo grupo. O que discrimina e' a "
                     "ULTIMA de ouro e a cobertura completa."},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
