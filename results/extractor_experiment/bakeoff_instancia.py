#!/usr/bin/env python3
"""Recuperar INSTANCIA, nao sessao. Zero chamada de modelo — so' cobertura.

O BM25 de hoje pontua a sessao INTEIRA: soma os casamentos ao longo de ~1600
palavras. Uma pergunta de contagem precisa de 2,6 sessoes que contem UMA
instancia curta do evento ("fui ao dentista ontem") diluida numa conversa sobre
outra coisa. Este braco troca a AGREGACAO: a sessao entra pela sua melhor
passagem (maximo), nao pela sua media (soma), e ocupa UMA vaga so'.

Nao e' o guloso de termos (que empatou): la' a diversidade era de TERMO, e numa
contagem as sessoes de ouro contem os mesmos termos, entao a novidade satura na
primeira e o guloso degenera em BM25. Aqui a diversidade e' de INSTANCIA.

Nao e' o bm25 b=0 (botao global de comprimento): b reescala, monotono, e
continua somando a sessao inteira. Max-pooling muda a unidade de agregacao —
sessao com 8 mencoes fracas sobe na soma e desce no maximo, e vice-versa.

Previsao registrada e commitada ANTES em `previsao_instancia.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../bakeoff_instancia.py
"""
from __future__ import annotations

import json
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

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.text import tokenize  # noqa: E402

CATEGORIA = "multi-session"
KS = (5, 10, 20, 30)
JANELA, PASSO = 120, 60
SAIDA = HERE / "resultados_instancia.json"

ESQUEMAS = ("par-max", "turno-max", "janela-max", "par-soma2", "par-hibrido")
PRIMARIO = "par-max"


# ---------------------------------------------------------------- instancias

def instancias_par(sessao: list[dict]) -> list[str]:
    """Turno do usuario + o turno do assistente logo depois."""
    saida, i = [], 0
    while i < len(sessao):
        turno = sessao[i]
        texto = f"{turno.get('role', '')}: {turno.get('content', '')}"
        if turno.get("role") == "user" and i + 1 < len(sessao) \
                and sessao[i + 1].get("role") != "user":
            prox = sessao[i + 1]
            texto += f"\n{prox.get('role', '')}: {prox.get('content', '')}"
            i += 2
        else:
            i += 1
        saida.append(texto)
    return saida


def instancias_turno(sessao: list[dict]) -> list[str]:
    return [f"{t.get('role', '')}: {t.get('content', '')}" for t in sessao]


def instancias_janela(sessao: list[dict]) -> list[str]:
    """Janela fixa de JANELA palavras, passo PASSO, sobre a sessao concatenada.

    Comprimento fixo torna a normalizacao de comprimento do BM25 inofensiva —
    e' o controle do risco declarado (turno curto inflado).
    """
    palavras = " ".join(
        f"{t.get('role', '')}: {t.get('content', '')}" for t in sessao).split()
    if not palavras:
        return [""]
    saida = []
    for inicio in range(0, max(len(palavras) - JANELA + PASSO, 1), PASSO):
        pedaco = palavras[inicio:inicio + JANELA]
        if pedaco:
            saida.append(" ".join(pedaco))
    return saida or [" ".join(palavras)]


CORTADORES = {"par": instancias_par, "turno": instancias_turno,
              "janela": instancias_janela}


# ---------------------------------------------------------------------- bm25

def bm25_scores(docs: list[list[str]], termos: list[str],
                b: float = 0.75, k1: float = 1.5) -> list[float]:
    n = len(docs)
    if n == 0:
        return []
    media = sum(len(d) for d in docs) / n
    freq = Counter(t for d in docs for t in set(d))
    saida = []
    for d in docs:
        tf = Counter(d)
        total = 0.0
        for t in termos:
            if t not in tf:
                continue
            idf = math.log(1 + (n - freq[t] + 0.5) / (freq[t] + 0.5))
            total += idf * tf[t] * (k1 + 1) / (
                tf[t] + k1 * (1 - b + b * len(d) / max(media, 1e-9)))
        saida.append(total)
    return saida


def _z(valores: list[float]) -> list[float]:
    if not valores:
        return []
    media = statistics.mean(valores)
    dp = statistics.pstdev(valores) or 1.0
    return [(v - media) / dp for v in valores]


def ordenar_sessoes(esquema: str, sessoes: list[list[dict]], consulta: str,
                    pontos_sessao: list[float]) -> list[int]:
    """Indices de sessao em ordem decrescente. Uma vaga por sessao."""
    corte = esquema.split("-")[0]
    dono, docs = [], []
    for i, s in enumerate(sessoes):
        for texto in CORTADORES[corte](s):
            dono.append(i)
            docs.append(tokenize(texto))
    termos = tokenize(consulta)
    pontos = bm25_scores(docs, termos)

    melhor = [0.0] * len(sessoes)
    segundo = [0.0] * len(sessoes)
    for i, p in zip(dono, pontos):
        if p > melhor[i]:
            melhor[i], segundo[i] = p, melhor[i]
        elif p > segundo[i]:
            segundo[i] = p

    if esquema.endswith("-max"):
        final = melhor
    elif esquema == "par-soma2":
        final = [m + 0.5 * s for m, s in zip(melhor, segundo)]
    elif esquema == "par-hibrido":
        final = [a + b for a, b in zip(_z(melhor), _z(pontos_sessao))]
    else:
        raise ValueError(esquema)
    return sorted(range(len(sessoes)), key=lambda i: -final[i])


# ---------------------------------------------------------------------- main

def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    retriever = make_retriever("bm25")

    nomes = ("bm25",) + ESQUEMAS
    acerto = {e: Counter() for e in nomes}
    palavras = {e: {k: [] for k in KS} for e in nomes}
    n_instancias = Counter()

    for qid in alvos:
        exemplo = exemplos[qid]
        item = bruto[qid]
        sessoes = item["haystack_sessions"]
        sids = item["haystack_session_ids"]
        if [u.session_id for u in exemplo.units] != list(sids):
            raise SystemExit(f"{qid}: ordem de sessao divergente entre "
                             f"dataset e bruto — o mapeamento nao vale")
        ouro = set(item["answer_session_ids"])
        pal_sessao = [len(u.text.split()) for u in exemplo.units]

        ordens = {}
        base = [r.unit_id for r in retriever.retrieve(
            exemplo.units, exemplo.query, len(exemplo.units))]
        pos = {u.id: i for i, u in enumerate(exemplo.units)}
        ordens["bm25"] = [pos[uid] for uid in base]
        pontos_sessao = bm25_scores([tokenize(u.text) for u in exemplo.units],
                                    tokenize(str(exemplo.query)))
        for esquema in ESQUEMAS:
            ordens[esquema] = ordenar_sessoes(
                esquema, sessoes, str(exemplo.query), pontos_sessao)
        n_instancias[qid] = sum(len(instancias_par(s)) for s in sessoes)

        for nome, ordem in ordens.items():
            for k in KS:
                sel = ordem[:k]
                if ouro.issubset({sids[i] for i in sel}):
                    acerto[nome][k] += 1
                palavras[nome][k].append(sum(pal_sessao[i] for i in sel))

    n = len(alvos)
    print(f"COBERTURA COMPLETA do ouro — {n} perguntas de contagem multi-sessao")
    print(f"instancias 'par' por pergunta: media "
          f"{statistics.mean(n_instancias.values()):.0f}\n")
    cab = f"  {'esquema':<14}" + "".join(f"{'top-'+str(k):>11}" for k in KS)
    print(cab + f"{'palavras top-10':>17}")
    linhas = {}
    for nome in nomes:
        linha = f"  {nome:<14}"
        for k in KS:
            linha += f"{acerto[nome][k]:>4}/{n} {acerto[nome][k]/n:>5.0%}"
        linha += f"{statistics.mean(palavras[nome][10]):>17.0f}"
        print(linha + ("   <- o de hoje" if nome == "bm25" else
                       "   <- PRIMARIO" if nome == PRIMARIO else ""))
        linhas[nome] = {
            "cobertura": {str(k): acerto[nome][k] for k in KS},
            "fracao": {str(k): acerto[nome][k] / n for k in KS},
            "palavras_top10": statistics.mean(palavras[nome][10]),
        }

    b10, b20 = acerto["bm25"][10], acerto["bm25"][20]
    print(f"\n  barra literal do pedido : top-10 >= {b10+1}/{n} OU top-20 >= {b20+1}/{n}")
    print(f"  barra declarada (+3)    : top-10 >= {b10+3}/{n} OU top-20 >= {b20+3}/{n}")
    melhor10 = max(ESQUEMAS, key=lambda e: acerto[e][10])
    melhor20 = max(ESQUEMAS, key=lambda e: acerto[e][20])
    print(f"  melhor top-10: {melhor10} {acerto[melhor10][10]}/{n} "
          f"({acerto[melhor10][10]-b10:+d})")
    print(f"  melhor top-20: {melhor20} {acerto[melhor20][20]}/{n} "
          f"({acerto[melhor20][20]-b20:+d})")
    passou = (acerto[melhor10][10] >= b10 + 3) or (acerto[melhor20][20] >= b20 + 3)
    print(f"  VALE A PENA (barra declarada): {passou}")

    SAIDA.write_text(json.dumps({
        "n": n, "ks": list(KS), "esquemas": linhas,
        "barra_literal": {"top10": b10 + 1, "top20": b20 + 1},
        "barra_declarada": {"top10": b10 + 3, "top20": b20 + 3},
        "vale_a_pena": passou,
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
