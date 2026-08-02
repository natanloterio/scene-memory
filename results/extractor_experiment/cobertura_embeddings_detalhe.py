#!/usr/bin/env python3
"""Descritivo, NAO decide barra: quem cobre o que, pergunta a pergunta.

Roda depois de `cobertura_embeddings.py` e reusa o cache de vetores — zero
chamada de GPU nova se o cache estiver quente. Existe para responder uma coisa
que a tabela agregada nao responde: se embedding e BM25 falham nas MESMAS
perguntas ou em perguntas diferentes. Se forem diferentes, a uniao dos dois vale
mais que qualquer um, e isso muda o proximo passo mesmo com o braco puro
falsificado.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from alvos_acervo import carregar_tudo  # noqa: E402
from cobertura_embeddings import (  # noqa: E402
    CACHE, GRANULARIDADES, KS, MODELOS, _digesto, trechos,
)
from sonda_enumerar import AGREGACAO  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402


def carrega(apelido: str, chave: str) -> dict[str, np.ndarray]:
    z = np.load(CACHE / f"{apelido}-{chave}.npz", allow_pickle=False)
    return dict(zip(z["chaves"].tolist(), z["vetores"]))


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == "multi-session"
             and AGREGACAO.search(str(exemplos[q].query))]
    ouro = {q: set(bruto[q].get("answer_session_ids", [])) for q in alvos}

    coberto: dict[str, dict[int, set[str]]] = {}

    r = make_retriever("bm25")
    ordem_bm25 = {}
    for q in alvos:
        unidades = exemplos[q].units
        pos = {u.id: i for i, u in enumerate(unidades)}
        ordem_bm25[q] = [pos[x.unit_id]
                         for x in r.retrieve(unidades, exemplos[q].query, 20)]
    coberto["bm25"] = {k: {q for q in alvos
                           if ouro[q].issubset({exemplos[q].units[i].session_id
                                                for i in ordem_bm25[q][:k]})}
                       for k in KS}

    for apelido, (_, _, _, instrucao) in MODELOS.items():
        for gran in GRANULARIDADES:
            try:
                vet = carrega(apelido, gran)
                cons = carrega(apelido, f"consulta-{gran}")
            except FileNotFoundError:
                print(f"  sem cache para {apelido}/{gran}, pulando")
                continue
            nome = f"{apelido}/{gran}"
            coberto[nome] = {k: set() for k in KS}
            for q in alvos:
                cv = cons[_digesto(instrucao + str(exemplos[q].query))]
                pontos = []
                for u in exemplos[q].units:
                    lista = [u.text] if gran == "sessao" else trechos(u.text)
                    m = np.stack([vet[_digesto(t)] for t in lista])
                    pontos.append(float((m @ cv).max()))
                idx = sorted(range(len(pontos)), key=lambda i: (-pontos[i], i))[:20]
                for k in KS:
                    if ouro[q].issubset({exemplos[q].units[i].session_id
                                         for i in idx[:k]}):
                        coberto[nome][k].add(q)

    n = len(alvos)
    print(f"\nCOMPLEMENTARIDADE contra o bm25, {n} perguntas de contagem")
    linhas = {}
    for nome, pork in coberto.items():
        if nome == "bm25":
            continue
        linha = {}
        for k in KS:
            a, b = coberto["bm25"][k], pork[k]
            linha[str(k)] = {
                "bm25": len(a), "emb": len(b),
                "so_bm25": len(a - b), "so_emb": len(b - a),
                "uniao": len(a | b), "uniao_frac": len(a | b) / n,
            }
        linhas[nome] = linha
        print(f"\n  {nome}")
        for k in KS:
            c = linha[str(k)]
            print(f"    top-{k:<3} bm25 {c['bm25']:>3}  emb {c['emb']:>3}"
                  f"  so-bm25 {c['so_bm25']:>3}  so-emb {c['so_emb']:>3}"
                  f"  uniao {c['uniao']:>3} ({c['uniao_frac']:.0%})")

    (HERE / "resultados_cobertura_embeddings_detalhe.json").write_text(
        json.dumps({"n": n, "complementaridade": linhas,
                    "nota": "DESCRITIVO. A uniao NAO e' um recuperador — "
                            "e' o teto de qualquer fusao dos dois, e so' pode "
                            "ser realizado gastando 2k sessoes em vez de k."},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito resultados_cobertura_embeddings_detalhe.json")


if __name__ == "__main__":
    main()
