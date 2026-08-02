#!/usr/bin/env python3
"""A UNIAO DE DOIS SORTEIOS do mesmo extrator — o ruido virando alavanca.

O teto (5674a7b) disse onde esta a folga: extracao e busca custam 28 perguntas
em 113, o raciocinio custa 2. O leitor nao e' o gargalo.

E ha' uma propriedade ja' medida que ataca a metade de extracao sem extrair nada
novo: o extrator NAO E' DETERMINISTICO. Dois sorteios do mesmo prompt na mesma
unidade compartilham de 11% a 71% das triplas. A sessao inteira tratou isso como
ruido a controlar — e' por isso que o `sorteio2` existe. Se a perda de extracao
e' o gargalo, a mesma propriedade e' uma ALAVANCA: a uniao de dois sorteios tem
recall maior que qualquer um deles.

Os dois caches ja' existem, ambos em k=10 para multi-sessao. Zero extracao nova.

O RISCO E' O MESMO DE SEMPRE NESTA BANCADA: mais fatos disputam o mesmo orcamento
de 2000 palavras, e foi exatamente assim que k=20 com corte ficou NOVE PONTOS
pior que k=5 com o mesmo corte. Por isso o braco mede tambem quantos fatos
distintos a uniao acrescenta — se ela acrescentar muito e o acerto nao subir, a
resposta e' diluicao e nao falta de recall.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_uniao_sorteios.py
"""
from __future__ import annotations

import importlib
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
import leitor as L  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import (AGREGACAO, SYSTEM_ENUMERAR_V2, cliente,  # noqa: E402
                            extrair_resposta)
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, ORCAMENTO, TOKENS = 10, 2000, 1024


def _fatos_do_cache(arquivo: Path, fonte: str) -> list[Extracted]:
    bruto = json.loads(arquivo.read_text(encoding="utf-8"))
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
    return fatos


def _id(f: Extracted) -> tuple:
    """A mesma identidade que `extract_uniao` usa para juntar dois prompts:
    (sujeito, relacao, objeto) em minusculas, SEM a citacao — dois sorteios
    citam trechos de tamanhos diferentes para o mesmo fato."""
    return (f.subject.strip().lower(), f.relation.strip().lower(),
            f.object.strip().lower())


def linhas(exemplo, k, cli, mod, dirs) -> tuple[list[str], int, int] | None:
    """(linhas, fatos do sorteio 1, fatos so' do sorteio 2)."""
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    juntos: list[Extracted] = []
    n_um = n_novo = 0
    for unidade in top:
        fonte = unidade.text[:24000]
        vistos: set[tuple] = set()
        for indice, diretorio in enumerate(dirs):
            arquivo = caminho(diretorio, exemplo.id, unidade, cli,
                              mod.SYSTEM, mod.build_user)
            if not arquivo.exists():
                return None
            for f in _fatos_do_cache(arquivo, fonte):
                chave = _id(f)
                if chave in vistos:
                    continue
                vistos.add(chave)
                juntos.append(f)
                if indice == 0:
                    n_um += 1
                else:
                    n_novo += 1
    saida = render(juntos).split("\n") if juntos else []
    for unidade in top:
        saida += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
    return saida, n_um, n_novo


def main() -> None:
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    d1 = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    d2 = HERE / "cache-extract_uniao-sorteio2-vertex_gemini-3-flash-preview"
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    memorias, um, novos, fora, linhas_mem = {}, [], [], 0, []
    for qid in alvos:
        res = linhas(exemplos[qid], K, cli_ex, mod, (d1, d2))
        if res is None:
            fora += 1
            continue
        todas, n1, n2 = res
        idx = C.selecionar_idx(todas, str(exemplos[qid].query), ORCAMENTO)
        memorias[qid] = "\n".join(todas[i] for i in idx)
        um.append(n1)
        novos.append(n2)
        linhas_mem.append(len(idx))
    qids = sorted(memorias)
    print(f"{CATEGORIA}: {len(qids)} perguntas de contagem, k={K}, "
          f"orcamento={ORCAMENTO}")
    if fora:
        print(f"  {fora} sem os DOIS caches, fora da conta")
    print(f"  fatos por pergunta: sorteio 1 = {statistics.mean(um):.0f}, "
          f"acrescentados pelo sorteio 2 = {statistics.mean(novos):.0f} "
          f"(+{statistics.mean(novos)/max(statistics.mean(um),1e-9):.0%})")
    print(f"  linhas que couberam na memoria: {statistics.mean(linhas_mem):.0f} "
          f"(no sorteio 1 sozinho eram ~236)")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    with ThreadPoolExecutor(16) as pool:
        brutas = list(pool.map(
            lambda q: L.responder(memorias[q], str(exemplos[q].query),
                                  _cli(), SYSTEM_ENUMERAR_V2), qids))
    respostas = {q: extrair_resposta(b)[0] for q, b in zip(qids, brutas)}
    sem_linha = sum(1 for b in brutas if not extrair_resposta(b)[1])
    if sem_linha:
        print(f"  AVISO: {sem_linha} respostas sem a linha ANSWER")
    with ThreadPoolExecutor(16) as pool:
        avaliadas = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), respostas[q], _cli()),
            qids))
    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}

    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{CATEGORIA}|k={K}|{ORCAMENTO}"]["por_pergunta"]
    simples = json.loads((HERE / "resultados_enumerar_v2.json").read_text(
        encoding="utf-8"))["enumerar"]["certo"]
    teto = json.loads((HERE / "resultados_teto_contagem.json").read_text(
        encoding="utf-8"))["com_raciocinio"]

    n = len(qids)
    c = sum(controle[q] for q in qids)
    s = sum(simples[q] for q in qids if q in simples)
    u = sum(certo[q] for q in qids)
    print(f"\n  controle (leitor do projeto)   {c:>4}/{n} = {c/n:>4.0%}")
    print(f"  sorteio 1 + enumerar v2        {s:>4}/{n} = {s/n:>4.0%}")
    print(f"  UNIAO DOS DOIS + enumerar v2   {u:>4}/{n} = {u/n:>4.0%}"
          f"   vs sorteio 1 {u - s:+d}   (piso de ruido: 1)")
    print(f"  teto medido                    {teto:>4}/{n} = {teto/n:>4.0%}")

    NUM = re.compile(r"-?\d[\d,]*\.?\d*")

    def numero(t):
        m = NUM.search(str(t).replace("$", ""))
        try:
            return float(m.group().replace(",", "").rstrip(".")) if m else None
        except ValueError:
            return None

    ab = ac = 0
    for q in qids:
        if certo[q]:
            continue
        a, g = numero(respostas[q]), numero(str(exemplos[q].gold_answer))
        if a is None or g is None:
            continue
        ab += a < g
        ac += a > g
    print(f"\n  erros: {ab} abaixo, {ac} acima "
          f"({ab/max(ab+ac,1):.0%} abaixo; no sorteio 1 era 69%)")

    destino = HERE / "resultados_uniao_sorteios.json"
    destino.write_text(json.dumps(
        {"n": n, "por_pergunta": certo, "respostas": respostas,
         "fatos_sorteio1": statistics.mean(um),
         "fatos_novos_sorteio2": statistics.mean(novos),
         "matcher": sum(match(respostas[q], str(exemplos[q].gold_answer))
                        for q in qids) / n},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
