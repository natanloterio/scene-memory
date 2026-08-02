#!/usr/bin/env python3
"""A CITACAO no lugar da tripla — a tripla e' bom indice e ma' evidencia?

Sete intervencoes mexeram em QUANTIDADE — k, orcamento, escopo perfeito, +33%
de fatos, classe, duas passadas de leitura — e deram entre -6 e 0. A unica que
moveu 28 perguntas trocou a REPRESENTACAO: texto cru das sessoes de ouro, 82%
contra 56%. E o contraste que fecha: 5291 palavras de linha de fato dao os
mesmos 54% que 1993 palavras de linha de fato.

Nao falta memoria. Falta o que a frase dizia.

`Extracted.quote` ja guarda a frase que aterrou cada fato, ja validada como
verbatim, e `render()` a joga fora. Este braco imprime a citacao.

DUAS COISAS QUE NAO MUDAM, DE PROPOSITO:

1. A SELECAO continua sendo BM25 sobre a TRIPLA. Ranquear pela frase de origem
   ja foi medido e custou 6 perguntas — o texto da citacao e' mais ruidoso para
   o BM25. Mudar ranqueamento e impressao juntos mediria os dois de uma vez.

2. O LEITOR e' o do projeto, sem enumerar, nas cinco categorias. Empilhar o v2
   aqui mediria duas coisas de uma vez.

O QUE MUDA NA CONTABILIDADE: a linha e' escolhida pela pontuacao da tripla e
PAGA o tamanho da citacao. Por isso a selecao nao pode ser `C.selecionar_idx` —
aquela funcao pontua e cobra na mesma string.

E TEXTO REPETIDO NAO PAGA DUAS VEZES: sao 1,2 fatos por citacao distinta, e
imprimir a mesma frase duas vezes queimaria orcamento por artefato. So' que
`C.selecionar_idx` NAO deduplica, e o invariante que eu tinha escrito aqui
quebrou na primeira pergunta por causa disso — 82 linhas dos dois lados, indices
diferentes. Havia triplas repetidas, e a minha selecao pulava umas e deixava
entrar outras.

Consertado do jeito que mantem UMA variavel: o CONTROLE roda pela MESMA funcao,
com `impresso == chave`. Os dois lados deduplicam, os dois pagam pelo que
imprimem, e a unica diferenca entre eles e' a string impressa. O controle
historico (benchmark_completo em A, varredura_k em B) continua sendo reportado
ao lado, como ancora — a distancia entre ele e o meu controle e' o efeito da
deduplicacao sozinha, e sai medida de graca.

Zero chamada de extracao — os dois caches ja existem.

Previsao registrada e commitada ANTES em `previsao_citacao.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_citacao.py
"""
from __future__ import annotations

import collections
import importlib
import json
import math
import statistics
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
FRACAS = ("multi-session", "temporal-reasoning")


def _selecionar_par(chaves: list[str], impressos: list[str], consulta: str,
                    orcamento: int) -> list[int]:
    """Pontua pela `chave`, cobra pelo `impresso`. Mesmo BM25 do projeto.

    Copiada de `curva_orcamento.selecionar_idx` com UMA diferenca: o custo de
    uma linha e' o tamanho do que sera' IMPRESSO, nao do que foi pontuado. O
    invariante (chaves == impressos devolve o mesmo que a funcao do projeto) e'
    verificado em tempo de execucao no main.
    """
    if not chaves:
        return []
    docs = [C._toks(linha) for linha in chaves]
    n = len(docs)
    media = sum(len(d) for d in docs) / max(n, 1)
    freq_doc = Counter(termo for d in docs for termo in set(d))
    consulta_toks = C._toks(consulta)
    k1, b = 1.5, 0.75

    def pontuar(d: list[str]) -> float:
        tf = Counter(d)
        total = 0.0
        for termo in consulta_toks:
            if termo not in tf:
                continue
            idf = math.log(1 + (n - freq_doc[termo] + 0.5) / (freq_doc[termo] + 0.5))
            norma = k1 * (1 - b + b * len(d) / max(media, 1e-9))
            total += idf * tf[termo] * (k1 + 1) / (tf[termo] + norma)
        return total

    ordem = sorted(range(n), key=lambda i: -pontuar(docs[i]))
    escolhidas, gasto, ja_impresso = [], 0, set()
    for i in ordem:
        texto = impressos[i]
        if texto in ja_impresso:
            continue                 # a mesma frase nao paga duas vezes
        custo = len(texto.split())
        if gasto + custo > orcamento:
            continue
        escolhidas.append(i)
        ja_impresso.add(texto)
        gasto += custo
        if gasto >= orcamento:
            break
    if not escolhidas:
        return [ordem[0]]
    return sorted(escolhidas)


def pares_de(exemplo, k: int, cli, mod, diretorio):
    """[(tripla, citacao)] antes de qualquer corte, ou None se faltar cache.

    Mesma montagem de `benchmark_completo` e `varredura_k`: fatos da uniao
    v1+v5, os aparados de borda que o aterramento tinha rejeitado, e as celulas
    de tabela convertidas por codigo — so' que carregando a citacao ao lado da
    tripla de cada linha.
    """
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    pares: list[tuple[str, str]] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
        if not arquivo.exists():
            return None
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
        for f in fatos:
            quals = "".join(f" [{k2}: {v}]" for k2, v in f.qualifiers)
            pares.append((f"{f.subject} {f.relation}: {f.object}{quals}",
                          " ".join(f.quote.split())))
    for unidade in top:
        # A citacao de uma celula de tabela e' a LINHA INTEIRA da tabela, que a
        # contem literalmente — mesmo aterramento, ver tabela_para_triplas.
        pares += [(f"{s} {r}: {o}", " ".join(cit.split()))
                  for s, r, o, cit in triplas(unidade.text[:24000])]
    return pares


def _rodar(qids, memorias, exemplos):
    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    with ThreadPoolExecutor(16) as pool:
        respostas = list(pool.map(
            lambda q: responder(memorias[q], str(exemplos[q].query), _cli()), qids))
    with ThreadPoolExecutor(16) as pool:
        notas = list(pool.map(
            lambda t: corrigir(str(exemplos[t[0]].query),
                               str(exemplos[t[0]].gold_answer), t[1], _cli()),
            list(zip(qids, respostas))))
    return dict(zip(qids, respostas)), dict(zip(qids, notas))


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    # A distancia entre as duas selecoes e' SO' a deduplicacao — verificado e
    # reportado, nao assumido. Se um dia elas divergirem por outra razao, este
    # numero muda e a divergencia aparece antes de virar conclusao.
    amostra = sorted(exemplos)[:12]
    iguais = 0
    for qid in amostra:
        pares = pares_de(exemplos[qid], 5, cli_ex, mod, diretorio)
        if pares is None:
            continue
        chaves = [c for c, _ in pares]
        meu = [chaves[i] for i in
               _selecionar_par(chaves, chaves, str(exemplos[qid].query), 600)]
        dele = [chaves[i] for i in
                C.selecionar_idx(chaves, str(exemplos[qid].query), 600)]
        iguais += set(meu) == set(dele)
    print(f"selecao com impresso == chave: mesmo CONJUNTO de linhas que a funcao "
          f"do projeto em {iguais}/{len(amostra)} perguntas\n")

    saida = {}
    for nome, k, orcamento, cats in (("A_k5_600", 5, 600, None),
                                     ("B_k10_2000", 10, 2000, FRACAS)):
        alvos = [q for q in sorted(exemplos)
                 if cats is None or exemplos[q].category in cats]
        mem = {"controle": {}, "citacao": {}}
        fora, linhas_n, dedup = 0, {"controle": [], "citacao": []}, []
        for qid in alvos:
            pares = pares_de(exemplos[qid], k, cli_ex, mod, diretorio)
            if pares is None:
                fora += 1
                continue
            chaves = [c for c, _ in pares]
            citas = [c for _, c in pares]
            consulta = str(exemplos[qid].query)
            # OS DOIS LADOS pela mesma funcao: mesma pontuacao, mesma
            # deduplicacao, mesma regra de custo. So' muda o que e' impresso.
            for lado, impressos in (("controle", chaves), ("citacao", citas)):
                idx = _selecionar_par(chaves, impressos, consulta, orcamento)
                mem[lado][qid] = "\n".join(impressos[i] for i in idx)
                linhas_n[lado].append(len(idx))
            dedup.append(len(pares) - len(set(citas)))
        qids = sorted(mem["citacao"])
        print(f"[{nome}] k={k}, orcamento={orcamento}, {len(qids)} perguntas"
              + (f", {fora} sem cache completo FORA DA CONTA" if fora else ""))
        for lado in ("controle", "citacao"):
            print(f"  {lado:<9} linhas {statistics.mean(linhas_n[lado]):>4.0f}   "
                  f"palavras {statistics.mean(len(mem[lado][q].split()) for q in qids):>5.0f}")
        print(f"  citacoes repetidas descartadas por pergunta: "
              f"{statistics.mean(dedup):.0f}")

        saida[nome] = {"k": k, "orcamento": orcamento}
        for lado in ("controle", "citacao"):
            respostas, notas = _rodar(qids, mem[lado], exemplos)
            saida[nome][lado] = {
                "palavras": statistics.mean(len(mem[lado][q].split()) for q in qids),
                "linhas": statistics.mean(linhas_n[lado]),
                "certo": {q: (notas[q] is True) for q in qids},
                "matcher": {q: bool(match(respostas[q], str(exemplos[q].gold_answer)))
                            for q in qids},
                "respostas": respostas,
                "abstencoes_do_corretor": sum(notas[q] is None for q in qids),
            }

    # --- controles, do cache, zero chamada -------------------------------
    bench = json.loads((HERE / "resultados_benchmark_completo.json").read_text(
        encoding="utf-8"))
    ctrl_A = {l["id"]: (bool(l["certo_corretor"]), bool(l["certo_matcher"]))
              for l in bench}
    varre = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))

    print(f"\n{'='*76}\nBRACO A — as 422, k=5, 600 palavras, leitor do projeto")
    print(f"{'categoria':<28}{'hist.':>7}{'controle':>10}{'CITACAO':>10}"
          f"{'delta':>8}{'matcher':>12}")
    A = saida["A_k5_600"]
    porcat = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for qid in A["citacao"]["certo"]:
        linha = porcat[exemplos[qid].category]
        linha[0] += 1
        linha[1] += ctrl_A[qid][0]                      # historico
        linha[2] += A["controle"]["certo"][qid]
        linha[3] += A["citacao"]["certo"][qid]
        linha[4] += A["controle"]["matcher"][qid]
        linha[5] += A["citacao"]["matcher"][qid]
    tot = [0] * 6
    for cat in sorted(porcat, key=lambda c: -porcat[c][0]):
        n, h, c, u, mc, mu = porcat[cat]
        tot = [a + b for a, b in zip(tot, (n, h, c, u, mc, mu))]
        print(f"{cat:<28}{h:>4}/{n:<3}{c:>5}/{n:<4}{u:>5}/{n:<4}{u-c:>+8d}"
              f"{mc:>7}->{mu:<4}")
    n, h, c, u, mc, mu = tot
    print(f"{'TOTAL':<28}{h:>4}/{n:<3}{c:>5}/{n:<4}{u:>5}/{n:<4}{u-c:>+8d}"
          f"{mc:>7}->{mu:<4}")
    print(f"{'':<28}{h/n:>7.0%}{c/n:>10.0%}{u/n:>10.0%}")
    print(f"  (hist. = benchmark_completo, SEM deduplicacao. controle = a mesma "
          f"tripla pela mesma funcao deste braco.)")

    print(f"\nBRACO B — o ponto de operacao, k=10, 2000 palavras")
    print(f"{'categoria':<28}{'hist.':>7}{'controle':>10}{'CITACAO':>10}{'delta':>8}")
    B = saida["B_k10_2000"]
    for cat in FRACAS:
        hist = varre[f"{cat}|k=10|2000"]["por_pergunta"]
        ids = [q for q in B["citacao"]["certo"] if exemplos[q].category == cat]
        h = sum(hist[q] for q in ids if q in hist)
        c = sum(B["controle"]["certo"][q] for q in ids)
        u = sum(B["citacao"]["certo"][q] for q in ids)
        print(f"{cat:<28}{h:>4}/{len(ids):<3}{c:>5}/{len(ids):<4}"
              f"{u:>5}/{len(ids):<4}{u-c:>+8d}")

    # --- as barras, declaradas antes -------------------------------------
    print(f"\n{'='*76}\nBARRAS DE FALSIFICACAO (previsao_citacao.json, commitada antes)")
    caiu = [cat for cat in porcat if porcat[cat][3] - porcat[cat][2] < -2]
    print(f"  total das 422 subiu {u-c:+d} (precisa de >= +5): "
          f"{'PASSA' if u - c >= 5 else 'FALHA'}")
    print(f"  categorias que cairam alem de 2: {len(caiu)} {caiu} "
          f"(morre com >= 2): {'PASSA' if len(caiu) < 2 else 'FALHA'}")
    pref = porcat.get("single-session-preference", [0] * 6)
    print(f"  aposta da preferencia: {pref[3]}/{pref[0]} (precisa de >= 8): "
          f"{'PASSA' if pref[3] >= 8 else 'FALHA'}")
    ids_ms = [q for q in B["citacao"]["certo"]
              if exemplos[q].category == "multi-session"]
    ms = sum(B["citacao"]["certo"][q] for q in ids_ms)
    print(f"  aposta da contagem: {ms}/{len(ids_ms)} (precisa de >= 75): "
          f"{'PASSA' if ms >= 75 else 'FALHA'}")

    destino = HERE / "resultados_citacao.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
