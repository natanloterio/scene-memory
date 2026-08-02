#!/usr/bin/env python3
"""O teto SEM o oraculo: texto cru recuperado por BM25, sem extracao nenhuma.

O braco do teto (5674a7b) entregou as sessoes de ouro DE GRACA e o leitor fez
82%. Este tira o presente e mantem todo o resto igual: o mesmo texto cru, o
mesmo leitor v2, os mesmos 2048 tokens — so' que as sessoes vem do BM25.

  cobertura completa, medida antes:  top-3 51%   top-5 61%   oraculo 100%
  palavras:                          top-3 6447  top-5 10423  oraculo 6091

A diferenca entre este braco e o teto e' exatamente o que o oraculo pagava.

POR QUE ELE EXISTE. Dez intervencoes na contagem; toda mudanca no que o leitor
ve em 2000 palavras caiu dentro de +-6, e a unica que moveu trocou linha de
fato por texto corrido. No MESMO tamanho: 5291 palavras de linha de fato dao
54%, 6091 de texto cru dao 82%. Se isso sobreviver a busca real, a conclusao
arquitetural e' que a memoria de fatos serve para achar ONDE ler.

Zero chamada de extracao — e' texto cru.

Previsao registrada e commitada ANTES em `previsao_texto_recuperado.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_texto_recuperado.py
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
# 2048 e' o que a celula texto_cru do braco do teto usou. A comparacao com o
# teto e' a que este braco existe para fazer, entao o orcamento de saida
# acompanha ELA, nao o controle do sistema. Declarado na previsao.
TOKENS = 2048
# Subido de 120000 para o braco amplo: com o teto antigo, 74 de 113 textos do
# top-10 batiam nele. Quanto ainda corta continua sendo contado e impresso.
CHARS_MAX = int(next((a.split('=', 1)[1] for a in sys.argv[1:]
                      if a.startswith('--chars=')), '120000'))
KS = tuple(int(x) for x in next(
    (a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--ks=')),
    '3,5').split(','))


def cliente():
    cli = set_token_budget(make_client(MODELO), TOKENS)
    cli.think = False
    return cli


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    retriever = make_retriever("bm25")

    memorias, cobertura, cortados = {}, {}, {}
    for k in KS:
        memorias[k], cobertura[k], cortados[k] = {}, [], 0
        for qid in alvos:
            exemplo = exemplos[qid]
            por_id = {u.id: u for u in exemplo.units}
            top = [por_id[r.unit_id]
                   for r in retriever.retrieve(exemplo.units, exemplo.query,
                                        min(k, len(exemplo.units)))]
            texto = "\n\n".join(u.text for u in top)
            if len(texto) > CHARS_MAX:
                cortados[k] += 1
                texto = texto[:CHARS_MAX]
            memorias[k][qid] = texto
            ouro = set(bruto[qid].get("answer_session_ids", []))
            cobertura[k].append(ouro.issubset({u.session_id for u in top}))

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente()
        return local.c

    saida = {}
    for k in KS:
        qids = alvos
        print(f"top-{k}: {len(qids)} perguntas, "
              f"{statistics.mean(len(memorias[k][q].split()) for q in qids):.0f} "
              f"palavras, cobertura completa {statistics.mean(cobertura[k]):.0%}"
              + (f", {cortados[k]} textos cortados em {CHARS_MAX} chars"
                 if cortados[k] else ""), flush=True)
        with ThreadPoolExecutor(10) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memorias[k][q], str(exemplos[q].query),
                                      _cli(), SYSTEM_ENUMERAR_V2), qids))
        pares = [extrair_resposta(b) for b in brutas]
        respostas = {q: p[0] for q, p in zip(qids, pares)}
        sem_linha = sum(1 for p in pares if not p[1])
        if sem_linha:
            print(f"  AVISO: {sem_linha} respostas sem a linha ANSWER")
        with ThreadPoolExecutor(10) as pool:
            avaliadas = list(pool.map(
                lambda q: L.corrigir(str(exemplos[q].query),
                                     str(exemplos[q].gold_answer),
                                     respostas[q], _cli()), qids))
        saida[f"top{k}"] = {
            "certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
            "respostas": respostas,
            "sem_linha_answer": sem_linha,
            "palavras": statistics.mean(len(memorias[k][q].split()) for q in qids),
            "cobertura_completa": statistics.mean(cobertura[k]),
            "matcher": sum(match(respostas[q], str(exemplos[q].gold_answer))
                           for q in qids) / len(qids),
        }

    sistema = json.loads((HERE / "resultados_citacao_enumerar.json").read_text(
        encoding="utf-8"))["tripla|enumerar_v2"]["certo"]
    teto_j = json.loads((HERE / "resultados_teto_contagem.json").read_text(
        encoding="utf-8"))

    n = len(alvos)
    s = sum(sistema[q] for q in alvos if q in sistema)
    tc = sum(teto_j["texto_cru"]["certo"][q] for q in alvos
             if q in teto_j["texto_cru"]["certo"])
    tp = sum(teto_j["texto_cru_pensando"]["certo"][q] for q in alvos
             if q in teto_j["texto_cru_pensando"]["certo"])

    print(f"\n  {'configuracao':<36}{'acerto':>13}{'palavras':>10}{'cobert.':>9}")
    print(f"  {'sistema: linha de fato, 2000 pal.':<36}{s:>4}/{n} = {s/n:>4.0%}"
          f"{2000:>10}{'79%':>9}")
    melhor = 0
    for k in KS:
        c = sum(saida[f"top{k}"]["certo"].values())
        melhor = max(melhor, c)
        print(f"  {f'TEXTO CRU do top-{k}':<36}{c:>4}/{n} = {c/n:>4.0%}"
              f"{saida[f'top{k}']['palavras']:>10.0f}"
              f"{saida[f'top{k}']['cobertura_completa']:>9.0%}")
    print(f"  {'teto: texto cru do OURO':<36}{tc:>4}/{n} = {tc/n:>4.0%}"
          f"{6091:>10}{'100%':>9}")
    print(f"  {'teto + raciocinio':<36}{tp:>4}/{n} = {tp/n:>4.0%}")

    print(f"\n  BARRA (previsao_texto_recuperado.json, commitada antes)")
    print(f"  melhor celula crua {melhor} contra o sistema {s}: {melhor - s:+d}")
    print(f"    morre com <= {s}: {'PASSA' if melhor > s else 'FALHA'}")
    print(f"    confirma forte com >= 78: {'SIM' if melhor >= 78 else 'nao'}")

    # A cobertura prediz o acerto? Separa "a busca falhou" de "o texto nao basta".
    for k in KS:
        cert = saida[f"top{k}"]["certo"]
        por_id = {u.id: u for u in exemplos[alvos[0]].units}  # noqa: F841
        com = [q for q, ok in zip(alvos, cobertura[k]) if ok]
        sem = [q for q, ok in zip(alvos, cobertura[k]) if not ok]
        cc = sum(cert[q] for q in com)
        cs = sum(cert[q] for q in sem)
        print(f"\n  top-{k}: com o ouro completo {cc}/{len(com)} = "
              f"{cc/max(len(com),1):.0%}   sem {cs}/{len(sem)} = "
              f"{cs/max(len(sem),1):.0%}")

    destino = HERE / f"resultados_texto_recuperado{'' if KS == (3, 5) else '_' + '_'.join(map(str, KS))}.json"
    destino.write_text(json.dumps(
        {"n": n, "sistema": s, "teto_texto_cru": tc, "teto_pensando": tp, **saida},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
