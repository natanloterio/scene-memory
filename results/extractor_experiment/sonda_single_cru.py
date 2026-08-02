#!/usr/bin/env python3
"""Texto cru + raciocinio nas duas categorias de SESSAO UNICA.

O tratamento pagou nas duas fracas: contagem +13, temporal +18. As de sessao
unica nunca o receberam — nenhuma rota do roteador as toca e elas caem no
tronco, k=5/600 de linha de fato.

A folga somada e' de 5 perguntas (user 63->65, assistant 52->55), entao este
braco nao pode render muito. Ele existe para responder OUTRA coisa: o mecanismo
"texto cru le' melhor" e' geral, ou e' propriedade de pergunta que precisa
varrer evidencia espalhada? Uma pergunta de sessao unica tem a resposta num
lugar so'; mais texto pode ser so' mais ruido.

SEM DATA: datar feriu multi-sessao e nao ha' hipotese de que ajude aqui.

Previsao registrada e commitada ANTES em `previsao_single_cru.json`.
"""
from __future__ import annotations

import collections, json, statistics, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIAS = ("single-session-user", "single-session-assistant")
K, TOKENS, CHARS_MAX = 5, 8192, 400000


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    bench = {l["id"]: l for l in json.loads(
        (HERE / "resultados_benchmark_completo.json").read_text(encoding="utf-8"))}
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category in CATEGORIAS and q in bench]
    r = make_retriever("bm25")
    memorias, cortou = {}, 0
    for q in alvos:
        e = exemplos[q]
        por = {u.id: u for u in e.units}
        top = [por[x.unit_id] for x in r.retrieve(e.units, e.query,
                                                  min(K, len(e.units)))]
        t = "\n\n".join(u.text for u in top)
        cortou += len(t) > CHARS_MAX
        memorias[q] = t[:CHARS_MAX]
    print(f"{len(alvos)} perguntas, k={K}, think=True, {TOKENS} tokens"
          + (f", {cortou} cortadas" if cortou else ""))
    print(f"  palavras/memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in alvos):.0f} "
          f"(o tronco usa 599 de linha de fato)")

    local = threading.local()
    def cli(tokens=TOKENS, pensar=True):
        nome = f"c{tokens}{pensar}"
        if not hasattr(local, nome):
            c = set_token_budget(make_client(MODELO), tokens); c.think = pensar
            setattr(local, nome, c)
        return getattr(local, nome)

    with ThreadPoolExecutor(10) as pool:
        resp = dict(zip(alvos, pool.map(
            lambda q: L.responder(memorias[q], str(exemplos[q].query), cli(),
                                  L.SYSTEM_LEITOR).strip(), alvos)))
    vazias = sum(1 for q in alvos if not resp[q])
    if vazias:
        print(f"  AVISO: {vazias} respostas vazias")

    def corrige(mapa):
        with ThreadPoolExecutor(10) as pool:
            av = list(pool.map(
                lambda q: L.corrigir(str(exemplos[q].query),
                                     str(exemplos[q].gold_answer), mapa[q],
                                     cli(256, False)), alvos))
        return {q: (a is True) for q, a in zip(alvos, av)}

    ctrl_resp = {q: bench[q]["resposta"] for q in alvos}
    ctrl = corrige(ctrl_resp)          # o TRONCO re-corrigido pela V3
    novo = corrige(resp)

    print(f"\n  {'categoria':<28}{'n':>5}{'tronco V3':>12}{'CRU+racio':>12}"
          f"{'delta':>8}{'matcher':>10}")
    saida = {}
    for c in CATEGORIAS:
        ids = [q for q in alvos if exemplos[q].category == c]
        a, b = sum(ctrl[q] for q in ids), sum(novo[q] for q in ids)
        mt = sum(match(resp[q], str(exemplos[q].gold_answer)) for q in ids)/len(ids)
        print(f"  {c:<28}{len(ids):>5}{a:>7}/{len(ids):<4}{b:>7}/{len(ids):<4}"
              f"{b-a:>+8d}{mt:>10.0%}")
        saida[c] = {"n": len(ids), "tronco": a, "cru": b}
    print(f"\n  BARRA (previsao_single_cru.json, commitada antes)")
    caiu = [c for c in CATEGORIAS if saida[c]["cru"] - saida[c]["tronco"] < -2]
    print(f"  morre se alguma cair mais de 2: {caiu or 'nenhuma'} — "
          f"{'FALHA' if caiu else 'PASSA'}")
    soma = sum(saida[c]["cru"] - saida[c]["tronco"] for c in CATEGORIAS)
    print(f"  confirma com >= +3 somados: {soma:+d} — "
          f"{'SIM' if soma >= 3 else 'nao'}")

    (HERE / "resultados_single_cru.json").write_text(json.dumps(
        {"por_categoria": saida, "certo_tronco": ctrl, "certo_cru": novo,
         "respostas": resp}, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_single_cru.json")


if __name__ == "__main__":
    main()
