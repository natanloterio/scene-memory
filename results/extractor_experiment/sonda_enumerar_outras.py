#!/usr/bin/env python3
"""Enumerar quebra as outras categorias? O teste que 8450f33 obriga.

O ganho de +9 foi medido em UMA categoria. O leitor da biblioteca atende as
422, e em 8450f33 uma variante de leitor que parecia ganhar trocou uma pergunta
por outra e foi rejeitada. Antes de levar isto para `scene_memory`, as outras
tres categorias precisam ser medidas.

  single-session-user        70
  single-session-assistant   56
  single-session-preference  30

Ponto de operacao: k=5 e corte de 600 palavras, que e' onde essas categorias tem
controle (o benchmark completo de 06322d2). NAO e' o ponto recomendado
(k=10/2000) — mas o que se pergunta aqui e' deriva, e deriva se mede contra o
controle que existe, com o mesmo braco base no mesmo ponto.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_enumerar_outras.py
"""
from __future__ import annotations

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
import leitor as L  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import (AGREGACAO, cliente, extrair_resposta,  # noqa: E402
                            variante_escolhida)
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
K, ORCAMENTO, TOKENS = 5, 600, 1024
OUTRAS = ("single-session-user", "single-session-assistant",
          "single-session-preference")


def main() -> None:
    exemplos, notas, cru = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    retriever = make_retriever("bm25")
    alvos = [q for q, n in notas.items() if n["categoria"] in OUTRAS]

    memorias, faltando = {}, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, K)]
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
            faltando += 1
            continue
        linhas = render(fatos).split("\n") if fatos else []
        for unidade in top:
            linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
        memorias[qid] = C.selecionar(linhas, str(exemplo.query), ORCAMENTO)

    qids = sorted(memorias)
    if faltando:
        print(f"  {faltando} perguntas sem extracao completa, fora da conta")
    de_contagem = [q for q in qids if AGREGACAO.search(str(exemplos[q].query))]
    print(f"{len(qids)} perguntas nas outras tres categorias, "
          f"{len(de_contagem)} delas de contagem\n")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    saida = {}
    rot, sys_enum = variante_escolhida()
    print(f"  variante do leitor: {rot}\n")
    for nome, system in (("base1024", SYSTEM_PROJETO), ("enumerar", sys_enum)):
        with ThreadPoolExecutor(16) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memorias[q], str(exemplos[q].query), _cli(), system),
                qids))
        if nome == "enumerar":
            pares = [extrair_resposta(b) for b in brutas]
            respostas = [p[0] for p in pares]
            sem_linha = sum(not p[1] for p in pares)
        else:
            respostas = [b.strip() for b in brutas]
            sem_linha = 0
        with ThreadPoolExecutor(16) as pool:
            avaliadas = list(pool.map(
                lambda t: L.corrigir(str(exemplos[t[0]].query),
                                     str(exemplos[t[0]].gold_answer), t[1], _cli()),
                list(zip(qids, respostas))))
        saida[nome] = {"certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
                       "respostas": dict(zip(qids, respostas)),
                       "sem_linha_answer": sem_linha,
                       "palavras": statistics.mean(len(r.split()) for r in respostas)}
        if sem_linha:
            print(f"  AVISO {nome}: {sem_linha} sem a linha ANSWER")

    def linha(nome, ids):
        c = sum(bool(notas[q]["certo_corretor"]) for q in ids)
        b = sum(saida["base1024"]["certo"][q] for q in ids)
        e = sum(saida["enumerar"]["certo"][q] for q in ids)
        return (f"  {nome:<30} benchmark {c:>3} = {c/len(ids):>4.0%}   "
                f"base(1024) {b:>3} = {b/len(ids):>4.0%}   "
                f"enumerar {e:>3} = {e/len(ids):>4.0%}   vs base {e - b:+d}")

    print(linha(f"AS {len(qids)} DAS OUTRAS", qids))
    for categoria in OUTRAS:
        ids = [q for q in qids if notas[q]["categoria"] == categoria]
        if ids:
            print(linha(categoria, ids))
    if de_contagem:
        print(linha(f"  (recorte) de contagem", de_contagem))
    print(f"\n  palavras por resposta ao corretor: "
          f"base {saida['base1024']['palavras']:.1f}, "
          f"enumerar {saida['enumerar']['palavras']:.1f}")
    longas = [q for q in qids if len(saida["enumerar"]["respostas"][q].split()) > 8]
    print(f"  respostas com mais de 8 palavras indo ao corretor: {len(longas)}")

    ganhou = sorted(q for q in qids if saida["enumerar"]["certo"][q]
                    and not saida["base1024"]["certo"][q])
    perdeu = sorted(q for q in qids if not saida["enumerar"]["certo"][q]
                    and saida["base1024"]["certo"][q])
    print(f"\n  ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    for q in perdeu[:10]:
        print(f"    PERDEU {q} [{notas[q]['categoria']}] ouro "
              f"{str(exemplos[q].gold_answer)[:40]!r}\n"
              f"       base     {saida['base1024']['respostas'][q][:70]!r}\n"
              f"       enumerar {saida['enumerar']['respostas'][q][:70]!r}")

    destino = HERE / f"resultados_enumerar_outras_{rot}.json"
    destino.write_text(json.dumps({"n": len(qids), **saida}, indent=2,
                                  ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
