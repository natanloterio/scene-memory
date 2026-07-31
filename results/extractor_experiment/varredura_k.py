#!/usr/bin/env python3
"""As duas categorias fracas contra os dois botoes: quantas conversas ler, e
quanto texto deixar chegar ao leitor.

O diagnostico dizia onde mexer. Cruzando as duas causas em multi-sessao:

  gold escrito na fonte?  top-5 completo?    n   acerto
  sim                     sim               43     63%
  sim                     nao               18     22%
  nao (tem que calcular)  sim               42     57%
  nao (tem que calcular)  nao               30     10%

Cobertura da busca decide; ter de CALCULAR custa pouco perto disso. E cobertura
completa vai de 64% (k=5) a 88% (k=20) so' lendo mais. O corte de 600 palavras,
medido a' parte, valia +3 pontos.

Os dois interagem, e e' por isso que a varredura e' cruzada e nao dois testes
soltos: ler 20 conversas com o corte de 600 pode ser PIOR que ler 5, porque o
mesmo orcamento passa a ser disputado por quatro vezes mais fatos. Medir so' k,
com o corte fixo, poderia concluir que ler mais nao ajuda.

Zero chamadas de extracao — le o cache que `extrair_topk.py` encheu. Se faltar
unidade, a pergunta fica de fora e o script DIZ quantas.

Uso: .../varredura_k.py [categoria]
"""
from __future__ import annotations

import collections
import importlib
import json
import statistics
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
from olhar_multissessao import carregar  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

KS = (5, 10, 20)
ORCAMENTOS = (600, 2000, None)          # None = sem corte
FRACAS = ("multi-session", "temporal-reasoning")
MODELO = "vertex:gemini-3-flash-preview"


def linhas_de(exemplo, k, cli, mod, diretorio):
    """As linhas da memoria antes de qualquer corte, ou None se faltar cache.

    Mesma montagem de `benchmark_completo.py`: fatos da uniao v1+v5, mais os
    aparados de borda que o aterramento tinha rejeitado, mais as celulas de
    tabela convertidas por codigo.
    """
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    fatos: list[Extracted] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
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
    categorias = (sys.argv[1],) if len(sys.argv) > 1 else FRACAS
    exemplos, notas, _ = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    saida = {}
    for categoria in categorias:
        alvos = [q for q, n in notas.items() if n["categoria"] == categoria]
        print(f"\n{'=' * 72}\n{categoria}: {len(alvos)} perguntas")

        # 1. monta as memorias de todas as combinacoes ANTES de chamar o leitor,
        #    para que uma falta de cache apareca agora e nao no meio da medicao
        cru = {}
        faltando = collections.Counter()
        for k in KS:
            for qid in alvos:
                linhas = linhas_de(exemplos[qid], k, cli, mod, diretorio)
                if linhas is None:
                    faltando[k] += 1
                    continue
                cru[(k, qid)] = linhas
        for k in KS:
            if faltando[k]:
                print(f"  AVISO k={k}: {faltando[k]} perguntas sem extracao "
                      f"completa, fora da conta desse k")

        print(f"\n{'k':>4}{'orcamento':>12}{'palavras':>10}{'n':>6}"
              f"{'matcher':>10}{'corretor':>10}")
        for k in KS:
            for orcamento in ORCAMENTOS:
                qids = [q for q in alvos if (k, q) in cru]
                if not qids:
                    continue
                memorias = {
                    q: ("\n".join(cru[(k, q)]) if orcamento is None
                        else C.selecionar(cru[(k, q)], str(exemplos[q].query), orcamento))
                    for q in qids}
                with ThreadPoolExecutor(16) as pool:
                    respostas = list(pool.map(
                        lambda q: responder(memorias[q], str(exemplos[q].query), _cli()),
                        qids))
                with ThreadPoolExecutor(16) as pool:
                    avaliadas = list(pool.map(
                        lambda t: corrigir(str(exemplos[t[0]].query),
                                           str(exemplos[t[0]].gold_answer),
                                           t[1], _cli()),
                        list(zip(qids, respostas))))
                n = len(qids)
                lex = sum(match(r, str(exemplos[q].gold_answer))
                          for q, r in zip(qids, respostas))
                llm = sum(x is True for x in avaliadas)
                pal = statistics.mean(len(memorias[q].split()) for q in qids)
                rot = "sem corte" if orcamento is None else str(orcamento)
                print(f"{k:>4}{rot:>12}{pal:>10.0f}{n:>6}{lex/n:>9.0%}{llm/n:>9.0%}",
                      flush=True)
                saida[f"{categoria}|k={k}|{rot}"] = {
                    "n": n, "palavras": round(pal), "matcher": lex / n,
                    "corretor": llm / n,
                    "por_pergunta": {q: bool(a is True)
                                     for q, a in zip(qids, avaliadas)}}

    destino = HERE / "resultados_varredura_k.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
