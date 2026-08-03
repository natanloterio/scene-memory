#!/usr/bin/env python3
"""CITACAO SOMADA ao acervo — o desenho que o braco do map-reduce deixou aberto.

O map-reduce por sessao morreu nas tres rotas. Mas deixou um achado limpo: com a
MESMA selecao de sessoes, o leitor faz 2/17 lendo a sessao inteira e 7/17 lendo
a citacao que o map extraiu daquela mesma sessao. O map ACHA a frase que o
leitor nao acha.

O que matou o C3 foi SUBSTITUIR o contexto pela frase: 29% a 35% de quebra em
qualquer rota, e 91% das quebras sao resposta errada — o modo mais caro, porque
vem sem sinal de duvida.

Esta celula testa a outra metade: as citacoes no TOPO da memoria de hoje, sem
remover uma palavra. O map ja' esta pago, entao custa so' o leitor e o corretor.

O CORTE QUE DECIDE nao e' o total, e' o acerto separado por onde a citacao veio:
de sessao de OURO, de sessao ERRADA, ou de lugar nenhum (o map devolve zero em 7
das 129). Se o ganho estiver so' no primeiro grupo e o dano so' no segundo, o
mecanismo e' "somar citacao QUANDO o map tem confianca", e nao "somar citacao".

Previsao commitada ANTES em `previsao_citacao_somada.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_citacao_somada.py [--pool=6]
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

CONTROLE = 118
TOKENS = 8192
POOL = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                 if a.startswith("--pool=")), "6"))


def main() -> None:
    exemplos, notas, cru = carregar()
    rodada = json.loads((HERE / "resultados_censo_sessao_rota_129.json").read_text(
        encoding="utf-8"))
    base = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]

    selecoes = rodada["selecoes"]          # {qid: [indices de sessao]}
    alvos = rodada.get("alvos", {})
    qids = sorted(selecoes)
    print(f"rota temporal: {len(qids)} perguntas, controle (acervo) {CONTROLE}")

    # ------------------------------------------------- a citacao, do cache do map
    C = __import__("censo_sessao")
    mapa = rodada.get("mapa") or {}
    citacoes, sem_citacao = {}, []
    for q in qids:
        trechos = []
        for i in selecoes[q]:
            t = str((mapa.get(q, {}) or {}).get(str(i), {}).get("trecho")
                    or (alvos.get(q, {}) or {}).get(str(i), "") or "").strip()
            if t:
                trechos.append(t)
        citacoes[q] = trechos
        if not trechos:
            sem_citacao.append(q)
    print(f"  citacoes: mediana {statistics.median(len(citacoes[q]) for q in qids):.0f}"
          f", zero em {len(sem_citacao)}")
    if len(sem_citacao) == len(qids):
        raise SystemExit(
            "GUARDA: nenhuma citacao foi recuperada do arquivo da rodada do map.\n"
            f"chaves disponiveis: {list(rodada)}\n"
            "Sem as citacoes esta celula nao existe — NAO rodei nada.")

    # ------------------------------- a memoria: citacao NO TOPO, acervo intacto
    memorias = {}
    for q in qids:
        m = memoria_k(exemplos[q], cru[q], 0)
        if m is None:
            continue
        acervo = m[0]
        if citacoes[q]:
            topo = "\n".join(f"- {t}" for t in citacoes[q])
            memorias[q] = (f"These lines were located as relevant to the "
                           f"question. The full record follows below them.\n"
                           f"{topo}\n\n{acervo}")
        else:
            memorias[q] = acervo

    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(POOL) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_PROJETO) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(4) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))

    total = sum(certo.values())
    print(f"\n  citacao somada  {total}/{len(qids)}   {total - CONTROLE:+d}"
          f"   previsao 118 [113, 122]")
    print("  " + ("PAGA" if total >= 121 else "MORRE: nao rende 3"))

    # --------------------------------------- o corte que decide: de onde veio
    ouro = {q: set(cru[q].get("answer_session_ids", [])) for q in qids}
    grupo = {}
    for q in qids:
        if not citacoes[q]:
            grupo[q] = "zero citacoes"
        else:
            sess = {exemplos[q].units[i].session_id for i in selecoes[q]
                    if i < len(exemplos[q].units)}
            grupo[q] = "de ouro" if sess & ouro[q] else "de sessao errada"
    print(f"\n{'grupo':<20}{'n':>4}{'hoje':>7}{'somada':>8}{'delta':>7}")
    for nome in ("de ouro", "de sessao errada", "zero citacoes"):
        g = [q for q in qids if grupo[q] == nome]
        if not g:
            continue
        a = sum(bool(base.get(q)) for q in g)
        b = sum(certo[q] for q in g)
        print(f"{nome:<20}{len(g):>4}{a:>7}{b:>8}{b - a:>+7}")

    destino = HERE / "resultados_citacao_somada.json"
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "total": total, "n": len(qids),
         "grupo": grupo, "certo": certo, "respostas": respostas,
         "citacoes_por_pergunta": {q: len(v) for q, v in citacoes.items()}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
