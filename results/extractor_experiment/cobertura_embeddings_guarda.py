#!/usr/bin/env python3
"""GUARDA: a cobertura e' relevancia ou e' estilo? Consulta TROCADA.

As sessoes de ouro do LongMemEval sao escritas e INJETADAS num palheiro de
conversas do ShareGPT. Ouro parece vida pessoal ("fui ao medico terca"),
palheiro parece despejo tecnico. Um modelo denso pode estar ranqueando
"isto e' uma conversa do dominio das perguntas" e acertar a cobertura sem
nunca ter casado a pergunta com a evidencia — artefato do banco, nao busca.

O teste: dar a cada pergunta o vetor de consulta de OUTRA pergunta e medir a
mesma cobertura. Se cair para perto do acaso, o sinal e' relevancia. Se ficar
alto, o numero publicado nao mede o que diz medir.

Controles na mesma tabela: o BM25 com consulta trocada (tem de desabar) e o
acaso puro (as k primeiras unidades na ordem do palheiro).

Isto NAO pode transformar um braco falsificado em aprovado — so' pode derrubar
um aprovado. Por isso pode rodar depois de ver o numero.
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
    n = len(alvos)
    ouro = {q: set(bruto[q].get("answer_session_ids", [])) for q in alvos}
    # troca deterministica: cada pergunta recebe a consulta da seguinte
    trocada = {q: alvos[(i + 1) % n] for i, q in enumerate(alvos)}

    def marca(nome, ordem):
        a = {k: sum(ouro[q].issubset({exemplos[q].units[i].session_id
                                      for i in ordem[q][:k]}) for q in alvos)
             for k in KS}
        print(f"  {nome:<34}" + "".join(f"{a[k]/n:>8.0%}" for k in KS), flush=True)
        return {str(k): a[k] / n for k in KS}

    saida = {}
    print(f"  {'config':<34}" + "".join(f"{'top-'+str(k):>8}" for k in KS) + "\n")

    # acaso: a ordem em que o palheiro chega
    saida["acaso (ordem do palheiro)"] = marca(
        "acaso (ordem do palheiro)", {q: list(range(20)) for q in alvos})

    r = make_retriever("bm25")
    for rot, fonte in (("real", lambda q: q), ("TROCADA", lambda q: trocada[q])):
        ordem = {}
        for q in alvos:
            unidades = exemplos[q].units
            pos = {u.id: i for i, u in enumerate(unidades)}
            ordem[q] = [pos[x.unit_id] for x in
                        r.retrieve(unidades, exemplos[fonte(q)].query, 20)]
        saida[f"bm25 consulta {rot}"] = marca(f"bm25 consulta {rot}", ordem)

    for apelido, (_, _, _, instrucao) in MODELOS.items():
        for gran in GRANULARIDADES:
            try:
                vet = carrega(apelido, gran)
                cons = carrega(apelido, f"consulta-{gran}")
            except FileNotFoundError:
                continue
            for rot, fonte in (("real", lambda q: q),
                               ("TROCADA", lambda q: trocada[q])):
                ordem = {}
                for q in alvos:
                    cv = cons[_digesto(instrucao + str(exemplos[fonte(q)].query))]
                    pontos = []
                    for u in exemplos[q].units:
                        lista = [u.text] if gran == "sessao" else trechos(u.text)
                        m = np.stack([vet[_digesto(t)] for t in lista])
                        pontos.append(float((m @ cv).max()))
                    ordem[q] = sorted(range(len(pontos)),
                                      key=lambda i: (-pontos[i], i))[:20]
                saida[f"{apelido}/{gran} consulta {rot}"] = marca(
                    f"{apelido}/{gran} consulta {rot}", ordem)

    (HERE / "resultados_cobertura_embeddings_guarda.json").write_text(
        json.dumps({"n": n, "cobertura": saida,
                    "leitura": "se a linha TROCADA de um modelo ficar muito "
                               "acima do acaso, parte da cobertura dele e' "
                               "estilo do palheiro, nao casamento pergunta-"
                               "evidencia."},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito resultados_cobertura_embeddings_guarda.json")


if __name__ == "__main__":
    main()
