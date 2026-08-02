#!/usr/bin/env python3
"""As 24 perguntas onde a busca por sessao falha. UMA definicao so'.

O runner de extracao e a sonda precisam do MESMO conjunto, e defini-lo duas
vezes deixaria os dois divergirem em silencio — o mesmo defeito que a
impressao digital do cache existe para eliminar. Fica aqui, e os dois importam.

Criterio, fixado antes de qualquer medicao: pergunta de contagem
(regex AGREGACAO) de multi-sessao cujas sessoes de evidencia NAO estao todas
no top-10 do BM25.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from sonda_enumerar import AGREGACAO  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

RAIZ = HERE.parents[1]
CATEGORIA = "multi-session"
K_BUSCA = 10


def carregar_tudo():
    bruto = {i["question_id"]: i for i in json.loads(
        (RAIZ / "data/lme_raw/longmemeval_s.json").read_text(encoding="utf-8"))}
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    return exemplos, bruto


def descobertas(exemplos=None, bruto=None) -> tuple[list[str], list[str]]:
    """(as que o top-10 NAO cobre, as que cobre) — entre as de contagem."""
    if exemplos is None or bruto is None:
        exemplos, bruto = carregar_tudo()
    retriever = make_retriever("bm25")
    fora, dentro = [], []
    for qid in sorted(exemplos):
        exemplo = exemplos[qid]
        if exemplo.category != CATEGORIA or not AGREGACAO.search(str(exemplo.query)):
            continue
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, K_BUSCA)]
        ouro = set(bruto[qid].get("answer_session_ids", []))
        (dentro if ouro.issubset({u.session_id for u in top}) else fora).append(qid)
    return fora, dentro


if __name__ == "__main__":
    fora, dentro = descobertas()
    print(f"{len(fora)} descobertas, {len(dentro)} cobertas")
    print("\n".join(fora))
