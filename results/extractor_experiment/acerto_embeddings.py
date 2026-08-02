#!/usr/bin/env python3
"""A cobertura do embedding VIRA acerto? O leitor paga a conta.

A etapa anterior (dff2ff1) mediu so' COBERTURA: qwen3-0.6b/trecho poe todas as
sessoes de ouro no top-10 em 102 das 113 perguntas de contagem, contra 89 do
BM25, e com 19.557 palavras contra 20.149. Nenhuma chamada de leitor foi feita
la'. Aqui e' feita.

O QUE MUDA E O QUE NAO MUDA. Nao muda o leitor (gemini-3-flash-preview,
SYSTEM_ENUMERAR_V2, think=False), nao muda o orcamento de saida (2048 tokens),
nao muda a memoria (texto CRU das sessoes, juntado por linha em branco na ordem
do ranqueador, sem truncagem). Muda UMA coisa: de onde vem as sessoes.

CONTROLES NA MESMA RODADA. As respostas do BM25 top-5, do BM25 top-20 e do
oraculo sao RELIDAS dos arquivos ja' publicados — sao as mesmas respostas, byte
a byte — e recorrigidas aqui com o mesmo corretor dos bracos novos. O BM25
top-10 e' rodado de novo SEM truncagem, porque o 75/113 publicado tinha 74 dos
113 textos cortados em 120.000 chars e nao serve de k pareado.

Previsao registrada e commitada ANTES em `previsao_acerto_embeddings.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../acerto_embeddings.py
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo  # noqa: E402
from cobertura_embeddings import trechos  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
TOKENS = 2048                 # o mesmo das celulas de texto cru publicadas
KS = (5, 10, 20)
PRIMARIO = ("qwen3/trecho top-10", "bm25 top-20")
INSTRUCAO = ("Instruct: Given a question about past conversations, "
             "retrieve the conversation sessions that answer it\nQuery: ")

_local = threading.local()


def _cli():
    if not hasattr(_local, "c"):
        c = set_token_budget(make_client(MODELO), TOKENS)
        c.think = False
        _local.c = c
    return _local.c


def _dig(t: str) -> str:
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def _npz(nome: str) -> dict[str, np.ndarray]:
    z = np.load(HERE / "cache-embeddings" / nome, allow_pickle=False)
    return dict(zip(z["chaves"].tolist(), z["vetores"]))


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    n = len(alvos)
    ouro = {q: set(bruto[q].get("answer_session_ids", [])) for q in alvos}

    # ---------------------------------------------------------- as memorias
    bm25 = make_retriever("bm25")
    ordem_bm25 = {}
    for q in alvos:
        por_id = {u.id: u for u in exemplos[q].units}
        pos = {u.id: i for i, u in enumerate(exemplos[q].units)}
        ordem_bm25[q] = [pos[r.unit_id] for r in bm25.retrieve(
            exemplos[q].units, exemplos[q].query, min(20, len(exemplos[q].units)))]
        del por_id

    vet, cons = _npz("qwen3-0.6b-trecho.npz"), _npz("qwen3-0.6b-consulta-trecho.npz")
    ordem_emb = {}
    for q in alvos:
        cv = cons[_dig(INSTRUCAO + str(exemplos[q].query))]
        pontos = [float((np.stack([vet[_dig(t)] for t in trechos(u.text)]) @ cv).max())
                  for u in exemplos[q].units]
        ordem_emb[q] = sorted(range(len(pontos)), key=lambda i: (-pontos[i], i))

    def celula(ordem, k):
        """(memoria por pergunta, cobertura completa por pergunta)."""
        mem, cob = {}, {}
        for q in alvos:
            un = exemplos[q].units
            top = [un[i] for i in ordem[q][:min(k, len(un))]]
            mem[q] = "\n\n".join(u.text for u in top)     # SEM truncagem
            cob[q] = ouro[q].issubset({u.session_id for u in top})
        return mem, cob

    bracos: dict[str, dict] = {}
    for k in KS:
        m, c = celula(ordem_bm25, k)
        bracos[f"bm25 top-{k}"] = {"mem": m, "cob": c}
        m, c = celula(ordem_emb, k)
        bracos[f"qwen3/trecho top-{k}"] = {"mem": m, "cob": c}

    # --------------------------------------------- respostas relidas do disco
    RELIDO = {
        "bm25 top-5": ("resultados_texto_recuperado.json", "top5"),
        "bm25 top-20": ("resultados_texto_recuperado_20_999.json", "top20"),
    }
    for nome, (arq, chave) in RELIDO.items():
        publicado = json.loads((HERE / arq).read_text(encoding="utf-8"))[chave]
        bracos[nome]["respostas"] = publicado["respostas"]
        bracos[nome]["sem_linha"] = publicado["sem_linha_answer"]

    teto = json.loads((HERE / "resultados_teto_contagem.json").read_text(
        encoding="utf-8"))["texto_cru"]
    bracos["oraculo (ouro)"] = {"mem": None, "cob": {q: True for q in alvos},
                                "respostas": teto["respostas"],
                                "sem_linha": teto["sem_linha_answer"],
                                "palavras": 6091.0}

    # ------------------------------------------------------- o leitor, agora
    for nome, b in bracos.items():
        if "respostas" in b:
            b.setdefault("sem_linha", 0)
            b["fonte"] = "relido do disco"
            continue
        b["fonte"] = "chamado nesta rodada"
        print(f"  leitor: {nome} "
              f"({statistics.mean(len(b['mem'][q].split()) for q in alvos):.0f} palavras, "
              f"cobertura {statistics.mean(b['cob'].values()):.0%})", flush=True)
        with ThreadPoolExecutor(10) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(b["mem"][q], str(exemplos[q].query),
                                      _cli(), SYSTEM_ENUMERAR_V2), alvos))
        pares = [extrair_resposta(x) for x in brutas]
        b["respostas"] = {q: p[0] for q, p in zip(alvos, pares)}
        b["sem_linha"] = sum(1 for p in pares if not p[1])
        b["vazias"] = sum(1 for p in pares if not p[0].strip())
        if b["sem_linha"]:
            print(f"    AVISO: {b['sem_linha']} respostas sem a linha ANSWER")

    # ------------------------------------------------------- os dois corretores
    for nome, b in bracos.items():
        for rotulo, sistema in (("V2", L.SYSTEM_CORRETOR), ("V1", L.SYSTEM_CORRETOR_V1)):
            with ThreadPoolExecutor(10) as pool:
                notas = list(pool.map(
                    lambda q: L.corrigir(str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         b["respostas"][q], _cli(), sistema), alvos))
            b[f"certo_{rotulo}"] = {q: (x is True) for q, x in zip(alvos, notas)}
            b[f"abstencoes_{rotulo}"] = sum(1 for x in notas if x is None)
        b["matcher"] = {q: bool(match(b["respostas"][q], str(exemplos[q].gold_answer)))
                        for q in alvos}
        if "palavras" not in b:
            b["palavras"] = statistics.mean(len(b["mem"][q].split()) for q in alvos)
        b["cobertura"] = statistics.mean(b["cob"].values())
        print(f"  corrigido: {nome}", flush=True)

    # ------------------------------------------------------------- a leitura
    ordem_relato = ([f"{fam} top-{k}" for k in KS for fam in ("bm25", "qwen3/trecho")]
                    + ["oraculo (ouro)"])

    print(f"\n  {'braco':<22}{'V2':>10}{'V1':>10}{'matcher':>10}"
          f"{'palavras':>10}{'cobert':>8}{'s/ANSWER':>10}")
    for nome in ordem_relato:
        b = bracos[nome]
        v2, v1 = sum(b["certo_V2"].values()), sum(b["certo_V1"].values())
        mt = sum(b["matcher"].values())
        print(f"  {nome:<22}{v2:>6}/{n}{v1:>6}/{n}{mt:>6}/{n}"
              f"{b['palavras']:>10.0f}{b['cobertura']:>8.0%}{b['sem_linha']:>10}")

    # checagem de arnes: os numeros publicados tem de voltar sob o corretor V1
    arnes = {"bm25 top-20": 79, "bm25 top-5": 66, "oraculo (ouro)": 91}
    print("\n  CHECAGEM DE ARNES (corretor V1, respostas relidas)")
    ok_arnes = True
    for nome, esperado in arnes.items():
        obtido = sum(bracos[nome]["certo_V1"].values())
        ok_arnes &= obtido == esperado
        print(f"    {nome:<20} esperado {esperado:>3}  obtido {obtido:>3}  "
              f"{'ok' if obtido == esperado else 'DIVERGE'}")

    trat, ctrl = PRIMARIO
    print(f"\n  BARRA (previsao_acerto_embeddings.json, commitada ANTES)")
    dif = {}
    for rotulo in ("V2", "V1"):
        a = sum(bracos[trat][f"certo_{rotulo}"].values())
        c = sum(bracos[ctrl][f"certo_{rotulo}"].values())
        dif[rotulo] = a - c
        print(f"    corretor {rotulo}: {trat} {a} contra {ctrl} {c} = {a-c:+d}")
    a = sum(bracos[trat]["matcher"].values())
    c = sum(bracos[ctrl]["matcher"].values())
    dif["matcher"] = a - c
    print(f"    matcher    : {a} contra {c} = {a-c:+d}")
    passou = dif["V2"] >= 6 and dif["V1"] > 0 and dif["matcher"] > 0
    print(f"    >= +6 no V2 E sinal positivo no V1 e no matcher: "
          f"{'PASSA' if passou else 'FALHA'}")

    # cruzamento pareado: saldo feito de que?
    print(f"\n  PAREADO {trat} contra {ctrl} (corretor V2)")
    ganhou = [q for q in alvos if bracos[trat]["certo_V2"][q] and not bracos[ctrl]["certo_V2"][q]]
    perdeu = [q for q in alvos if not bracos[trat]["certo_V2"][q] and bracos[ctrl]["certo_V2"][q]]
    print(f"    de errado para certo: {len(ganhou)}   de certo para errado: {len(perdeu)}")

    # acerto separado por cobertura
    print(f"\n  {'braco':<22}{'com o ouro completo':>22}{'sem':>18}")
    for nome in ordem_relato:
        b = bracos[nome]
        com = [q for q in alvos if b["cob"][q]]
        sem = [q for q in alvos if not b["cob"][q]]
        cc = sum(b["certo_V2"][q] for q in com)
        cs = sum(b["certo_V2"][q] for q in sem)
        print(f"  {nome:<22}{cc:>10}/{len(com):<3} = {cc/max(len(com),1):>4.0%}"
              f"{cs:>8}/{len(sem):<3} = {cs/max(len(sem),1):>4.0%}")

    saida = {
        "n": n,
        "primario": {"tratamento": trat, "controle": ctrl, "diferenca": dif,
                     "passou": bool(passou),
                     "ganhou": ganhou, "perdeu": perdeu},
        "arnes_reproduziu": bool(ok_arnes),
        "bracos": {nome: {
            "fonte": b["fonte"],
            "palavras": b["palavras"],
            "cobertura_completa": b["cobertura"],
            "sem_linha_answer": b["sem_linha"],
            "abstencoes_V2": b["abstencoes_V2"],
            "abstencoes_V1": b["abstencoes_V1"],
            "certo_V2": sum(b["certo_V2"].values()),
            "certo_V1": sum(b["certo_V1"].values()),
            "matcher": sum(b["matcher"].values()),
            "por_pergunta_V2": b["certo_V2"],
            "respostas": b["respostas"],
        } for nome, b in bracos.items()},
    }
    (HERE / "resultados_acerto_embeddings.json").write_text(
        json.dumps(saida, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito resultados_acerto_embeddings.json")


if __name__ == "__main__":
    main()
