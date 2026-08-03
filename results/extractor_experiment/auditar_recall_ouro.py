#!/usr/bin/env python3
"""O BM25 ja' acha as sessoes de ouro das 17? ZERO CHAMADA DE MODELO.

POR QUE ISTO VEM ANTES DO MAP. O braco do censo aposta que escolher sessoes e'
o gargalo. Se um ranqueador de 1990 ja' poe as sessoes de ouro no top-5, entao
escolher NAO e' o gargalo — a informacao certa ja' estava na frente do leitor em
k=5, e k=5 mediu 104 contra 118 do acervo. Nesse caso o meu canal A esta morto
antes de gastar, e a causa das 17 nao e' selecao.

Se o recall do BM25 for baixo, o oposto: existe uma tarefa de selecao real, o
BM25 nao a resolve, e o map por sessao tem o que consertar.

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

    destino = HERE / "resultados_recall_ouro_17.json"
    destino.write_text(json.dumps(
        {"posicoes": pos, "tipos": tipos,
         "por_k": {str(k): {
             "ouro_completo": sum(1 for q in pos if pos[q] and max(pos[q]) < k),
             "ao_menos_um": sum(1 for q in pos if pos[q] and min(pos[q]) < k)}
             for k in KS},
         "mediana_posicao": statistics.median(todas), "n": len(pos)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
