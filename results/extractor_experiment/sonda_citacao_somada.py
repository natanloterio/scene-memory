#!/usr/bin/env python3
"""CITACAO SOMADA ao acervo — a metade que o braco do map-reduce deixou aberta.

O map-reduce por sessao morreu nas tres rotas. Deixou um achado limpo: com a
MESMA selecao de sessoes, o leitor faz 2/17 lendo a sessao inteira e 7/17 lendo
a citacao que o map extraiu daquela mesma sessao. O map ACHA a frase que o
leitor nao acha.

O que matou o C3 foi SUBSTITUIR o contexto pela frase: 29% a 35% de quebra em
qualquer rota, e 91% das quebras sao resposta errada — o modo mais caro, porque
vem sem sinal de duvida.

Esta celula testa a outra metade: as citacoes no TOPO da memoria de hoje, sem
remover uma palavra. O renderizador e' `censo_sessao.render_acervo_com_citacoes`,
escrito pelo proprio braco; nao reescrevo o que ja' existe. O map ja' esta pago
nas 129, entao isto custa so' leitor e corretor.

O CORTE QUE DECIDE nao e' o total, e' o acerto separado por onde a citacao veio:
sessao de OURO, sessao ERRADA, ou lugar nenhum. Se o ganho estiver so' no
primeiro e o dano so' no segundo, o mecanismo e' "somar citacao QUANDO o map tem
confianca" e nao "somar citacao".

Previsao commitada ANTES em `previsao_citacao_somada.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_citacao_somada.py [--pool=6]
"""
from __future__ import annotations

import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import censo_sessao as C  # noqa: E402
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
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    qids = sorted(q for q, r in pub["rotas"].items() if r == "temporal")
    rotas = {q: "temporal" for q in qids}
    print(f"rota temporal: {len(qids)} perguntas, controle (acervo) {CONTROLE}")

    # o map ja' foi pago nas 129 — isto e' releitura de cache
    alvos, mapa, contexto, custo = C.rodar_map(exemplos, cru, qids, rotas)
    print(f"  map: {custo['chamadas_map']} chamadas, {custo['segundos']}s, "
          f"sem parse {custo['sem_parse']}")

    memorias, com_nota = {}, []
    for q in qids:
        blocos, hoje, alin = contexto[q]
        idx = C.selecionar(mapa[q], blocos)
        texto, tem = C.render_acervo_com_citacoes(
            exemplos[q], cru[q], blocos, mapa[q], idx, alin)
        memorias[q] = texto
        if tem:
            com_nota.append(q)
    print(f"  com citacao no topo: {len(com_nota)} de {len(qids)}"
          f"   sem nenhuma: {len(qids) - len(com_nota)}")
    print(f"  palavras: mediana "
          f"{statistics.median(len(memorias[q].split()) for q in qids):.0f}")

    # GUARDA INTERNA: onde nao ha citacao, o pedido e' identico ao de hoje.
    iguais = sum(1 for q in qids if q not in com_nota
                 and memorias[q] == memoria_k(exemplos[q], cru[q], 0)[0])
    fora = len(qids) - len(com_nota) - iguais
    print(f"  guarda: {iguais} sem-citacao identicas ao de hoje"
          + (f"   ATENCAO: {fora} divergem" if fora else ""))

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
          f"    previsao 118 [113, 122]")
    print("  " + ("PAGA" if total >= 121 else "MORRE: nao rende 3"))

    # ------------------------------------- o corte que decide: de onde veio
    grupo = {}
    for q in qids:
        blocos, _, _ = contexto[q]
        idx = C.selecionar(mapa[q], blocos)
        if q not in com_nota:
            grupo[q] = "zero citacoes"
            continue
        ouro = set(cru[q].get("answer_session_ids", []))
        sess = {blocos[i][3] for i in idx if i < len(blocos)
                and mapa[q].get(i, {}).get("trecho")}
        grupo[q] = "de ouro" if sess & ouro else "de sessao errada"

    print(f"\n{'grupo':<20}{'n':>4}{'hoje':>7}{'somada':>8}{'delta':>7}")
    tabela = {}
    for nome in ("de ouro", "de sessao errada", "zero citacoes"):
        g = [q for q in qids if grupo[q] == nome]
        if not g:
            continue
        a = sum(bool(base.get(q)) for q in g)
        b = sum(certo[q] for q in g)
        tabela[nome] = [len(g), a, b]
        print(f"{nome:<20}{len(g):>4}{a:>7}{b:>8}{b - a:>+7}")

    destino = HERE / "resultados_citacao_somada.json"
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "total": total, "n": len(qids),
         "com_nota": len(com_nota), "guarda_identicas": iguais,
         "por_grupo": tabela, "grupo": grupo, "certo": certo,
         "respostas": respostas}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
