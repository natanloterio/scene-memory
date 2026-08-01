#!/usr/bin/env python3
"""O extrator com CLASSE, lido pelo melhor leitor conhecido.

Uma variavel contra `sonda_enumerar --variante=v2`: os mesmos 113 alvos, o mesmo
k=10, o mesmo orcamento de 2000, o MESMO prompt de leitor. So' muda de onde os
fatos vieram — extracao simples contra extracao com `class`.

O piso de ruido do extrator ja' esta' medido e e' de 1 pergunta em 122
(sorteio2, a0b8088... na verdade e61d7e7). Efeito menor que isso e' sorteio.

Zero chamada de extracao: le o cache que `extrair_classe.py` encheu.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_classe.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import extract_classe as MOD  # noqa: E402
import leitor as L  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import (AGREGACAO, SYSTEM_ENUMERAR_V2, cliente,  # noqa: E402
                            extrair_resposta)
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, ORCAMENTO, TOKENS = 10, 2000, 1024
CACHE = HERE / "cache-extract_classe-vertex_gemini-3-flash-preview"


def linhas_com_classe(exemplo, k, cli):
    """As mesmas linhas dos outros bracos, vindas do cache com classe."""
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    fatos: list[Extracted] = []
    for unidade in top:
        arquivo = MOD.caminho_classe(CACHE, exemplo.id, unidade, cli)
        if not arquivo.exists():
            return None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        fatos.extend(
            Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
            for f in bruto["facts"])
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
    linhas = render(fatos).split("\n") if fatos else []
    for unidade in top:
        linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
    return linhas


def main() -> None:
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    memorias, fora, com_classe, linhas_tot = {}, 0, 0, 0
    for qid in alvos:
        linhas = linhas_com_classe(exemplos[qid], K, cli_ex)
        if linhas is None:
            fora += 1
            continue
        idx = C.selecionar_idx(linhas, str(exemplos[qid].query), ORCAMENTO)
        com_classe += sum("[class: " in linhas[i] for i in idx)
        linhas_tot += len(idx)
        memorias[qid] = "\n".join(linhas[i] for i in idx)
    qids = sorted(memorias)
    print(f"{CATEGORIA}: {len(qids)} perguntas de contagem, k={K}, "
          f"orcamento={ORCAMENTO}")
    if fora:
        print(f"  {fora} sem cache completo, fora da conta")
    print(f"  linhas com [class: ...]: {com_classe}/{linhas_tot} = "
          f"{com_classe/max(linhas_tot,1):.0%}")
    print(f"  linhas por memoria: {linhas_tot/max(len(qids),1):.0f}   "
          f"palavras: {statistics.mean(len(memorias[q].split()) for q in qids):.0f}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    saida = {}
    for nome, system in (("base1024", SYSTEM_PROJETO),
                         ("enumerar_v2", SYSTEM_ENUMERAR_V2)):
        with ThreadPoolExecutor(16) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memorias[q], str(exemplos[q].query),
                                      _cli(), system), qids))
        if nome == "enumerar_v2":
            respostas = [extrair_resposta(b)[0] for b in brutas]
        else:
            respostas = [b.strip() for b in brutas]
        with ThreadPoolExecutor(16) as pool:
            avaliadas = list(pool.map(
                lambda t: L.corrigir(str(exemplos[t[0]].query),
                                     str(exemplos[t[0]].gold_answer), t[1], _cli()),
                list(zip(qids, respostas))))
        saida[nome] = {"certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
                       "respostas": dict(zip(qids, respostas))}

    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{CATEGORIA}|k={K}|{ORCAMENTO}"]["por_pergunta"]
    simples = json.loads((HERE / "resultados_enumerar_v2.json").read_text(
        encoding="utf-8"))

    c = sum(controle[q] for q in qids)
    sb = sum(simples["base1024"]["certo"][q] for q in qids if q in simples["base1024"]["certo"])
    se = sum(simples["enumerar"]["certo"][q] for q in qids if q in simples["enumerar"]["certo"])
    cb = sum(saida["base1024"]["certo"][q] for q in qids)
    ce = sum(saida["enumerar_v2"]["certo"][q] for q in qids)
    n = len(qids)
    print(f"\n  nas {n} perguntas de contagem:\n")
    print(f"  {'extracao':<12}{'leitor':<14}{'acerto':>12}")
    print(f"  {'simples':<12}{'do projeto':<14}{c:>4}/{n} = {c/n:>4.0%}")
    print(f"  {'simples':<12}{'base1024':<14}{sb:>4}/{n} = {sb/n:>4.0%}")
    print(f"  {'simples':<12}{'enumerar v2':<14}{se:>4}/{n} = {se/n:>4.0%}")
    print(f"  {'COM CLASSE':<12}{'base1024':<14}{cb:>4}/{n} = {cb/n:>4.0%}"
          f"   vs simples {cb - sb:+d}")
    print(f"  {'COM CLASSE':<12}{'enumerar v2':<14}{ce:>4}/{n} = {ce/n:>4.0%}"
          f"   vs simples {ce - se:+d}   (piso de ruido do extrator: 1)")

    NUM = re.compile(r"-?\d[\d,]*\.?\d*")

    def numero(t):
        m = NUM.search(str(t).replace("$", ""))
        try:
            return float(m.group().replace(",", "").rstrip(".")) if m else None
        except ValueError:
            return None

    ab = ac = 0
    for q in qids:
        if saida["enumerar_v2"]["certo"][q]:
            continue
        a, g = numero(saida["enumerar_v2"]["respostas"][q]), numero(str(exemplos[q].gold_answer))
        if a is None or g is None:
            continue
        ab += a < g
        ac += a > g
    print(f"\n  erros com classe + v2: {ab} abaixo, {ac} acima "
          f"({ab/max(ab+ac,1):.0%} abaixo; na extracao simples era 69%)")

    destino = HERE / "resultados_classe.json"
    destino.write_text(json.dumps(
        {"n": n, "linhas_com_classe": com_classe, "linhas_total": linhas_tot,
         **saida,
         "matcher": sum(match(saida["enumerar_v2"]["respostas"][q],
                              str(exemplos[q].gold_answer)) for q in qids) / n},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
