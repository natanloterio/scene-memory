#!/usr/bin/env python3
"""Quanto das 600 palavras vem das sessoes que CONTEM a resposta.

Um caso aberto a mao (078150f1) mostrou o fato decisivo — `user raised: $250` —
extraido, retirado da sessao certa, e DESCARTADO na selecao por orcamento: 153
linhas candidatas, 65 couberam, e a linha da resposta ficou de fora enquanto
entravam as Olimpiadas de 1976 e uma tabela de treino.

Um caso nao e' um padrao. Aqui a mesma medida roda nas 133: de cada linha
selecionada se sabe de que sessao veio, e se separa quanto veio de sessao de
evidencia contra quanto veio de distrator. Se as erradas tiverem pureza mais
baixa que as certas, o gargalo e' a selecao — que e' um mecanismo de 40 linhas,
nao uma capacidade que falta ao modelo.

Zero chamadas de modelo: tudo sai do cache de extracao.
"""
from __future__ import annotations

import importlib
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

ORCAMENTO = 600
CATEGORIA = "multi-session"


def linhas_com_origem(exemplo, cli, mod, diretorio, k=5):
    """[(linha, unit_id)] na mesma ordem que `benchmark_completo.py` monta."""
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    saida: list[tuple[str, str]] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
        if not arquivo.exists():
            return None, None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        fatos = [Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                 for f in bruto["facts"]]
        for item, motivo in bruto["rejected"]:
            if motivo != "quote not found verbatim in the source":
                continue
            res = aparar(str(item.get("quote", "")), fonte, str(item.get("object", "")))
            if not res:
                continue
            janela, posicao = res
            fatos.append(Extracted(
                speaker="", subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")),
                object=str(item.get("object", "")), quote=janela,
                start=posicao, end=posicao + len(janela), qualifiers=()))
        if fatos:
            saida += [(linha, unidade.id) for linha in render(fatos).split("\n")]
    for unidade in top:
        saida += [(f"{s} {r}: {o}", unidade.id)
                  for s, r, o, _ in triplas(unidade.text[:24000])]
    return saida, top


def main() -> None:
    exemplos, notas, cru = carregar()
    cli = cliente_de("vertex:gemini-3-flash-preview", 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    puras = {True: [], False: []}
    perdidas = {True: [], False: []}
    for qid, nota in notas.items():
        if nota["categoria"] != CATEGORIA:
            continue
        e = exemplos[qid]
        pares, top = linhas_com_origem(e, cli, mod, diretorio)
        if pares is None:
            continue
        ouro_sids = set(cru[qid].get("answer_session_ids", []))
        ouro_uids = {u.id for u in e.units if u.session_id in ouro_sids}
        linhas = [linha for linha, _ in pares]
        escolhidas = set(C.selecionar_idx(linhas, str(e.query), ORCAMENTO))

        de_ouro = [i for i, (_, uid) in enumerate(pares) if uid in ouro_uids]
        if not de_ouro:
            continue
        certo = bool(nota["certo_corretor"])
        # pureza: das linhas que entraram, quantas vem de sessao de evidencia
        if escolhidas:
            puras[certo].append(
                sum(1 for i in escolhidas if pares[i][1] in ouro_uids) / len(escolhidas))
        # perda: das linhas de evidencia disponiveis, quantas ficaram de fora
        perdidas[certo].append(
            sum(1 for i in de_ouro if i not in escolhidas) / len(de_ouro))

    print(f"{CATEGORIA}, orcamento de {ORCAMENTO} palavras\n")
    print(f"{'':<12}{'n':>5}{'pureza media':>16}{'evidencia jogada fora':>25}")
    for certo, rot in ((True, "acertou"), (False, "errou")):
        p, d = puras[certo], perdidas[certo]
        print(f"{rot:<12}{len(p):>5}{statistics.mean(p):>15.0%}"
              f"{statistics.mean(d):>24.0%}")
    print("\npureza = fracao das linhas que entraram vindas de sessao de evidencia")
    print("jogada fora = fracao das linhas de evidencia que NAO couberam")


if __name__ == "__main__":
    main()
