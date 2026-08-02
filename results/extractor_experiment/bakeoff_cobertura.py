#!/usr/bin/env python3
"""Quem cobre mais o ouro no MESMO numero de sessoes. Zero chamada de modelo.

O texto cru do top-10 deu 66% e o teto com as sessoes certas de graca da 81%.
Os 15 pontos entre os dois sao INTEIROS de busca: 79% de cobertura contra 100%.
E' o unico fator que sobrou depois de onze intervencoes em representacao.

Este script nao mede acerto — mede COBERTURA, que e' o pre-requisito dele, e
custa zero. So' o vencedor paga chamada de leitor.

CINCO RANQUEADORES, todos sobre o texto cru das sessoes:

  bm25          o de hoje
  bm25 b=0      sem penalidade de comprimento. A evidencia de contagem pode
                estar em sessoes curtas que a normalizacao empurra para baixo
  bm25 b=1      penalidade cheia, o contrario — controle do anterior
  uniao/termo   para cada termo da pergunta, as 2 melhores sessoes SO' por ele;
                uniao. Ataca o casamento de vocabulario: a sessao de ouro que
                casa forte com UM termo e fraco com o resto
  cobertura     guloso por cobertura de termos: escolhe a sessao que cobre mais
                termos da pergunta AINDA NAO cobertos. A pergunta de contagem
                precisa de 2,6 sessoes que juntas respondem, e o BM25 escolhe k
                sessoes cada uma parecida com a pergunta inteira — redundantes
                entre si. Esta e' a unica que otimiza o CONJUNTO

Uso: /home/loterio/anaconda3/bin/python3 .../bakeoff_cobertura.py
"""
from __future__ import annotations

import math
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from alvos_acervo import carregar_tudo  # noqa: E402
from sonda_enumerar import AGREGACAO  # noqa: E402

from scene_memory.text import tokenize  # noqa: E402

CATEGORIA = "multi-session"
KS = (3, 5, 10)


def _stats(docs):
    n = len(docs)
    media = sum(len(d) for d in docs) / max(n, 1)
    freq = Counter(t for d in docs for t in set(d))
    return n, media, freq


def _bm25(docs, consulta, b=0.75, k1=1.5, termos=None):
    n, media, freq = _stats(docs)
    qt = termos if termos is not None else tokenize(consulta)
    saida = []
    for d in docs:
        tf = Counter(d)
        total = 0.0
        for t in qt:
            if t not in tf:
                continue
            idf = math.log(1 + (n - freq[t] + 0.5) / (freq[t] + 0.5))
            total += idf * tf[t] * (k1 + 1) / (
                tf[t] + k1 * (1 - b + b * len(d) / max(media, 1e-9)))
        saida.append(total)
    return saida


def ranquear(nome, docs, consulta, k):
    """Indices das k unidades escolhidas, na ordem do esquema."""
    if nome == "bm25":
        pontos = _bm25(docs, consulta)
    elif nome == "bm25 b=0":
        pontos = _bm25(docs, consulta, b=0.0)
    elif nome == "bm25 b=1":
        pontos = _bm25(docs, consulta, b=1.0)
    elif nome == "uniao/termo":
        escolhidos: list[int] = []
        por_termo = {}
        for t in dict.fromkeys(tokenize(consulta)):
            p = _bm25(docs, consulta, termos=[t])
            por_termo[t] = sorted(range(len(docs)), key=lambda i: -p[i])[:2]
        # intercala: a 1a de cada termo, depois a 2a — assim k pequeno nao e'
        # gasto todo no primeiro termo
        for posicao in (0, 1):
            for t in por_termo:
                i = por_termo[t][posicao]
                if i not in escolhidos:
                    escolhidos.append(i)
        base = _bm25(docs, consulta)
        resto = sorted(range(len(docs)), key=lambda i: -base[i])
        for i in resto:
            if len(escolhidos) >= k:
                break
            if i not in escolhidos:
                escolhidos.append(i)
        return escolhidos[:k]
    elif nome == "cobertura":
        qt = [t for t in dict.fromkeys(tokenize(consulta))]
        n, media, freq = _stats(docs)
        idf = {t: math.log(1 + (n - freq.get(t, 0) + 0.5) / (freq.get(t, 0) + 0.5))
               for t in qt}
        conjuntos = [set(d) & set(qt) for d in docs]
        base = _bm25(docs, consulta)
        escolhidos, cobertos = [], set()
        while len(escolhidos) < k:
            melhor, melhor_ganho = None, -1.0
            for i in range(len(docs)):
                if i in escolhidos:
                    continue
                ganho = sum(idf[t] for t in conjuntos[i] - cobertos)
                # desempate pelo BM25, para nao virar sorteio quando o ganho
                # marginal zera — e ele zera assim que os termos acabam
                ganho += base[i] * 1e-6
                if ganho > melhor_ganho:
                    melhor, melhor_ganho = i, ganho
            if melhor is None:
                break
            escolhidos.append(melhor)
            cobertos |= conjuntos[melhor]
        return escolhidos
    else:
        raise ValueError(nome)
    return sorted(range(len(docs)), key=lambda i: -pontos[i])[:k]


ESQUEMAS = ("bm25", "bm25 b=0", "bm25 b=1", "uniao/termo", "cobertura")


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    acerto = {e: {k: 0 for k in KS} for e in ESQUEMAS}
    palavras = {e: {k: [] for k in KS} for e in ESQUEMAS}
    for qid in alvos:
        exemplo = exemplos[qid]
        docs = [tokenize(u.text) for u in exemplo.units]
        ouro = set(bruto[qid].get("answer_session_ids", []))
        for esquema in ESQUEMAS:
            for k in KS:
                idx = ranquear(esquema, docs, str(exemplo.query), k)
                sess = [exemplo.units[i] for i in idx]
                acerto[esquema][k] += ouro.issubset({u.session_id for u in sess})
                palavras[esquema][k].append(sum(len(u.text.split()) for u in sess))

    n = len(alvos)
    print(f"COBERTURA COMPLETA do ouro, {n} perguntas de contagem\n")
    print(f"  {'esquema':<14}" + "".join(f"{'top-'+str(k):>10}" for k in KS)
          + "   palavras no top-10")
    for esquema in ESQUEMAS:
        linha = f"  {esquema:<14}"
        for k in KS:
            linha += f"{acerto[esquema][k]/n:>10.0%}"
        linha += f"{statistics.mean(palavras[esquema][10]):>15.0f}"
        print(linha + ("   <- o de hoje" if esquema == "bm25" else ""))

    melhor = max(ESQUEMAS, key=lambda e: acerto[e][10])
    ganho = acerto[melhor][10] - acerto["bm25"][10]
    print(f"\n  melhor no top-10: {melhor} com {acerto[melhor][10]}/{n}"
          f" ({ganho:+d} contra o bm25)")
    print(f"  cada ponto de cobertura vale ~0,8 pergunta de acerto pelo corte "
          f"medido (81% quando coberta, 12% quando nao)")


if __name__ == "__main__":
    main()
