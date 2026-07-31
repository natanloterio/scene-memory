#!/usr/bin/env python3
"""O sistema inteiro nas 422 perguntas, quebrado por categoria.

Tudo que foi construido em 2026-07-31 foi ajustado em 44 perguntas de UMA
categoria, varias delas inspecionadas uma a uma. Este script e' o teste de
generalizacao: 369 das 422 nunca foram vistas, e 63% do conjunto e' multi-sessao
ou raciocinio temporal, estruturalmente diferentes do que foi otimizado.

A previsao esta em previsao_benchmark_completo.json, registrada e commitada
ANTES de rodar.

Reporta os DOIS criterios. O `substring_match_relaxed` sustenta todo numero
historico do projeto; o corretor LLM foi medido hoje errando 6 de 44 a menos que
ele, e subestimando o leitor em 9 perguntas. Publicar so' um dos dois esconderia
qual parte do resultado e' do sistema e qual e' da regua.
"""
from __future__ import annotations

import collections
import importlib
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

ORCAMENTO = 600
MODELO = "vertex:gemini-3-flash-preview"


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    ids = sorted(exemplos)
    retriever = make_retriever("bm25")
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    memorias, faltando = {}, []
    for qid in ids:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, 5)]
        fatos: list[Extracted] = []
        completo = True
        for unidade in top:
            arquivo = caminho(diretorio, qid, unidade, cli, mod.SYSTEM, mod.build_user)
            if not arquivo.exists():
                completo = False
                break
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
        if not completo:
            faltando.append(qid)
            continue
        linhas = render(fatos).split("\n")
        for unidade in top:
            linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
        memorias[qid] = C.selecionar(linhas, str(exemplo.query), ORCAMENTO)

    if faltando:
        print(f"AVISO: {len(faltando)} perguntas sem extracao completa, fora da conta")
    alvos = [q for q in ids if q in memorias]

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    with ThreadPoolExecutor(16) as pool:
        respostas = list(pool.map(
            lambda q: responder(memorias[q], str(exemplos[q].query), _cli()), alvos))
    with ThreadPoolExecutor(16) as pool:
        notas = list(pool.map(
            lambda t: corrigir(str(exemplos[t[0]].query),
                               str(exemplos[t[0]].gold_answer), t[1], _cli()),
            list(zip(alvos, respostas))))

    por_cat = collections.defaultdict(lambda: [0, 0, 0, 0])   # n, lex, llm, abst
    for qid, resposta, nota in zip(alvos, respostas, notas):
        c = por_cat[exemplos[qid].category]
        c[0] += 1
        c[1] += match(resposta, str(exemplos[qid].gold_answer))
        c[2] += nota is True
        c[3] += nota is None

    print(f"\n{'categoria':<30}{'n':>5}{'matcher':>12}{'corretor':>12}")
    tn = tl = tc = 0
    for cat in sorted(por_cat, key=lambda c: -por_cat[c][0]):
        n, lex, llm, ab = por_cat[cat]
        tn += n; tl += lex; tc += llm
        print(f"{cat:<30}{n:>5}{lex/n:>11.0%}{llm/n:>11.0%}"
              + (f"   ({ab} abst.)" if ab else ""))
    print(f"{'TOTAL':<30}{tn:>5}{tl/tn:>11.0%}{tc/tn:>11.0%}")

    # SANIDADE DO CORRETOR NAS CATEGORIAS NOVAS. Ele foi calibrado em 22 casos
    # de single-session-assistant; multi-sessao e temporal tem gabarito de outra
    # forma. Esta checagem nao precisa do meu julgamento: usa so' casos em que a
    # verdade e' inequivoca.
    #   - resposta IDENTICA ao gabarito tem de ser aceita;
    #   - recusa ("i don't know", "not mentioned") tem de ser rejeitada.
    # Errar nesses e' defeito do corretor, e sem esta checagem eu leria o
    # resultado como desempenho do sistema.
    RECUSAS = ("i don't know", "i do not know", "not mentioned", "no information",
               "cannot determine", "not specified")
    obvias_sim = obvias_sim_ok = obvias_nao = obvias_nao_ok = 0
    for qid, resposta, nota in zip(alvos, respostas, notas):
        gold = str(exemplos[qid].gold_answer).strip().rstrip(".").lower()
        limpa = resposta.strip().rstrip(".").lower()
        if limpa and limpa == gold:
            obvias_sim += 1
            obvias_sim_ok += nota is True
        elif any(m in limpa for m in RECUSAS):
            obvias_nao += 1
            obvias_nao_ok += nota is False
    print(f"\nsanidade do corretor (verdade inequivoca, sem julgamento meu):")
    print(f"  resposta identica ao gabarito, aceita: {obvias_sim_ok}/{obvias_sim}")
    print(f"  recusa do leitor, rejeitada          : {obvias_nao_ok}/{obvias_nao}")
    if obvias_sim and obvias_sim_ok < obvias_sim:
        print("  *** o corretor RECUSOU resposta identica ao gabarito — leia com desconfianca")
    if obvias_nao and obvias_nao_ok < obvias_nao:
        print("  *** o corretor ACEITOU uma recusa — leia com desconfianca")

    saida = HERE / "resultados_benchmark_completo.json"
    saida.write_text(json.dumps([
        {"id": q, "categoria": exemplos[q].category, "resposta": r,
         "certo_corretor": n, "certo_matcher": match(r, str(exemplos[q].gold_answer)),
         "palavras_memoria": len(memorias[q].split())}
        for q, r, n in zip(alvos, respostas, notas)], indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {saida.name}")


if __name__ == "__main__":
    main()
