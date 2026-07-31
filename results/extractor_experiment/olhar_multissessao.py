#!/usr/bin/env python3
"""O que sao, concretamente, as perguntas multi-sessao que o sistema erra.

O benchmark completo deu 44% aqui, em 133 perguntas — a maior categoria e a
segunda pior. "44%" nao diz o que esta quebrado. Este script abre os casos.

Alem da pergunta / gabarito / resposta, mede a coisa que decide se o gargalo e'
de BUSCA ou de RACIOCINIO: quantas sessoes de evidencia a pergunta exige, e
quantas delas o top-5 do BM25 realmente trouxe. Se a evidencia nem entra, o
leitor nao tinha como; se entra e a resposta erra, o problema e' combinar.

Uso: /home/loterio/anaconda3/bin/python3 .../olhar_multissessao.py [n_casos]
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from scene_memory import datasets  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

CATEGORIA = "multi-session"
RESULTADOS = HERE / "resultados_benchmark_completo.json"
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"


def carregar():
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    notas = {r["id"]: r for r in json.loads(RESULTADOS.read_text(encoding="utf-8"))}
    cru = {i["question_id"]: i for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    return exemplos, notas, cru


def cobertura(exemplo, cru_item, k=5):
    """(quantas sessoes de evidencia, quantas entraram no top-k, posicoes)."""
    retriever = make_retriever("bm25")
    top = [r.unit_id for r in retriever.retrieve(exemplo.units, exemplo.query, k)]
    por_id = {u.id: u for u in exemplo.units}
    ouro_sids = set(cru_item.get("answer_session_ids", []))
    ouro_uids = {u.id for u in exemplo.units if u.session_id in ouro_sids}
    posicoes = [i for i, uid in enumerate(top) if uid in ouro_uids]
    return len(ouro_uids), len(posicoes), posicoes, top, ouro_uids, por_id


def main() -> None:
    limite = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    exemplos, notas, cru = carregar()
    alvos = [q for q, n in notas.items()
             if n["categoria"] == CATEGORIA]
    erros = [q for q in alvos if not notas[q]["certo_corretor"]]

    dist = collections.Counter()
    faltou = collections.Counter()
    for qid in alvos:
        n_ouro, n_achado, *_ = cobertura(exemplos[qid], cru[qid])
        dist[n_ouro] += 1
        if not notas[qid]["certo_corretor"]:
            faltou[(n_ouro, n_achado)] += 1

    print(f"{CATEGORIA}: {len(alvos)} perguntas, {len(erros)} erradas\n")
    print("quantas SESSOES de evidencia cada pergunta exige:")
    for n in sorted(dist):
        print(f"  {n} sessoes: {dist[n]:>4} perguntas")

    print("\nnos ERROS — (sessoes exigidas, quantas o top-5 trouxe):")
    for (exigidas, achadas), c in sorted(faltou.items(), key=lambda x: -x[1]):
        print(f"  exige {exigidas}, achou {achadas}: {c:>3} erros")

    print("\n" + "=" * 78)
    for qid in erros[:limite]:
        e = exemplos[qid]
        n_ouro, n_achado, pos, *_ = cobertura(e, cru[qid])
        print(f"\n--- {qid}  (evidencia em {n_ouro} sessoes, top-5 trouxe "
              f"{n_achado} nas posicoes {pos})")
        print(f"PERGUNTA : {e.query}")
        print(f"GABARITO : {e.gold_answer}")
        print(f"RESPOSTA : {notas[qid]['resposta'][:300]}")


if __name__ == "__main__":
    main()
