#!/usr/bin/env python3
"""Ate onde o BM25 conseguiria chegar se o top-5 fosse maior.

Metade dos erros multi-sessao acontece com cobertura PARCIAL: acerto de 60%
quando as sessoes de evidencia entram todas, 15% quando falta alguma. Antes de
inventar um retriever novo, vale medir a coisa mais barata do mundo: quanto
sobe a cobertura so' aumentando k.

Reporta cobertura COMPLETA (todas as sessoes de evidencia no top-k), que e' o
que a pergunta exige — nao recall medio, que ficaria bonito recuperando 3 de 4
e ainda assim deixando a conta errada.
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

KS = (5, 10, 20, 30, 50)


def main() -> None:
    exemplos, notas, cru = carregar()
    por_cat = collections.defaultdict(list)
    for qid, n in notas.items():
        por_cat[n["categoria"]].append(qid)

    retriever = make_retriever("bm25")
    print(f"{'categoria':<28}{'n':>5}" + "".join(f"{'k=' + str(k):>9}" for k in KS)
          + f"{'sessoes':>9}")
    for cat in sorted(por_cat, key=lambda c: -len(por_cat[c])):
        alvos = por_cat[cat]
        completos = collections.Counter()
        total_sessoes = 0
        for qid in alvos:
            e = exemplos[qid]
            ouro_sids = set(cru[qid].get("answer_session_ids", []))
            ouro = {u.id for u in e.units if u.session_id in ouro_sids}
            total_sessoes += len(e.units)
            ordem = [r.unit_id
                     for r in retriever.retrieve(e.units, e.query, max(KS))]
            for k in KS:
                if ouro and ouro <= set(ordem[:k]):
                    completos[k] += 1
        n = len(alvos)
        print(f"{cat:<28}{n:>5}"
              + "".join(f"{completos[k]/n:>8.0%} " for k in KS)
              + f"{total_sessoes/n:>8.0f} ")


if __name__ == "__main__":
    main()
