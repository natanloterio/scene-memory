#!/usr/bin/env python3
"""DATAR o acervo no tronco e na contagem — as duas rotas que ainda leem sem data.

A data foi o que destravou KU. A lei numero 1 do projeto dizia que texto cru
perde por 23 em knowledge-update; com o acervo DATADO ele ganha por 5. O que
faltava era a data, nao a compressao.

Temporal e KU ja' leem datado. Tronco e contagem nao.

O CONTRA: "datar a contagem -4" esta na lista do que nao refazer. Foi medido com
cabecalho de sessao sobre o TOP-20 — outra condicao de memoria. O padrao de que
a condicao muda o veredito ja' se repetiu duas vezes hoje: k sobre linha de fato
rendia ~0 e sobre texto cru rende +10; texto cru sem data perdia por 23 em KU e
com data ganha por 5.

UMA VARIAVEL por celula: o prefixo [AAAA/MM/DD] por sessao e "Today:" no topo.

Previsao registrada e commitada ANTES em `previsao_datar_acervo.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_datar_acervo.py
"""
from __future__ import annotations

import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402
from sonda_acervo_rotas import memoria_acervo  # noqa: E402
from sonda_licenca_v3 import LICENCA_V3  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

CHARS_MAX = 700000
CONTROLE = {"tronco": 122, "contagem": 117}

# --licenca3 troca a licenca da rota de contagem pela V3, que tem a clausula de
# valor derivado, e NAO data a memoria. E' outro braco no mesmo arquivo porque a
# montagem da memoria de acervo por rota vive aqui e duplica-la seria o defeito
# que a impressao digital existe para eliminar.
LICENCA3 = "--licenca3" in sys.argv

# Concorrencia configuravel. Com 12 threads e 79 mil palavras por pedido, o
# Vertex devolveu 429 apos 9 tentativas — o limite e' de TAXA, nao de cota do
# dia: uma chamada solta logo depois passou. Memoria de acervo pede menos
# paralelismo que as celulas de top-k.
POOL = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                 if a.startswith("--pool=")), "12"))


def acervo_datado(rota: str, exemplo, cru_item, denso):
    """(texto, cortou?) — o acervo da rota, agora com data. None sem alinhamento.

    A ORDEM e' a mesma da celula de acervo daquela rota (BM25 no tronco, densa na
    contagem): mudar ordem e data juntas mediria as duas de uma vez, que e' o
    confound que esta bancada mais paga para nao cometer.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    if rota == "contagem":
        ordem = denso.ordem(exemplo)
        top = ([exemplo.units[i] for i in ordem] if ordem is not None
               else list(exemplo.units))
    else:
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
            exemplo.units, exemplo.query, len(exemplo.units))]
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    partes = [f"Today: {hoje}"]
    for u in top:
        partes.append(f"[{datas[u.ts].split(' (')[0]}]\n{u.text}")
    texto = "\n\n".join(partes)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = {}
    for rota, dados in json.loads((HERE / "resultados_acervo_rotas.json").read_text(
            encoding="utf-8")).items():
        base.update(dados["certo"])

    denso = S.Denso()
    juiz = S.cliente(256, False)
    saida = {}
    for rota in (["contagem"] if LICENCA3 else ["tronco", "contagem"]):
        alvos = sorted(q for q, r in pub["rotas"].items() if r == rota)
        system, tokens, pensar = S.LEITOR[rota]
        if LICENCA3:
            system = SYSTEM_ENUMERAR_V2 + LICENCA_V3
        cli = S.cliente(tokens, pensar)

        memorias, fora, cortadas = {}, [], 0
        for q in alvos:
            m = (memoria_acervo(rota, exemplos[q], denso) if LICENCA3
                 else acervo_datado(rota, exemplos[q], cru[q], denso))
            if m is None:
                fora.append(q)
                continue
            memorias[q] = m[0]
            cortadas += m[1]
        qids = sorted(memorias)

        with ThreadPoolExecutor(POOL) as pool:
            brutas = dict(zip(qids, pool.map(
                lambda q: L._chamar(L.CACHE_RESPOSTA, cli, system,
                                    L.user_leitor(memorias[q],
                                                  str(exemplos[q].query))), qids)))
        if rota == "contagem":
            pares = {q: extrair_resposta(b) for q, b in brutas.items()}
            respostas = {q: p[0] for q, p in pares.items()}
            sem_linha = sum(1 for p in pares.values() if not p[1])
        else:
            respostas = {q: (b or "").strip() for q, b in brutas.items()}
            sem_linha = 0

        with ThreadPoolExecutor(POOL) as pool:
            certo = dict(zip(qids, pool.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        for q in alvos:
            certo.setdefault(q, False)

        total, ctrl = sum(certo.values()), CONTROLE[rota]
        print(f"\n{rota}: {len(alvos)} perguntas, controle (acervo sem data) {ctrl}")
        print(f"  {'licenca v3    ' if LICENCA3 else 'acervo DATADO '} {total:>4}/{len(alvos)}  {total/len(alvos):>4.0%}"
              f"   {total-ctrl:+d}   sem alinhamento {len(fora)}, cortadas {cortadas}"
              + (f", sem linha ANSWER {sem_linha}" if rota == "contagem" else ""))
        print("  " + ("PAGA" if total > ctrl else "MORRE: o total da rota nao subiu"))

        n = collections.Counter()
        ca = collections.Counter()
        cd = collections.Counter()
        for q in alvos:
            c = notas[q]["categoria"]
            n[c] += 1
            ca[c] += bool(base.get(q))
            cd[c] += bool(certo[q])
        for c in sorted(n):
            print(f"    {c:<28}{ca[c]:>4} -> {cd[c]:<4} {cd[c]-ca[c]:+d}   de {n[c]}")

        saida[rota] = {"controle": ctrl, "total": total, "n": len(alvos),
                       "sem_alinhamento": fora, "cortadas": cortadas,
                       "sem_linha_answer": sem_linha, "certo": certo,
                       "respostas": respostas,
                       "por_categoria": {c: [ca[c], cd[c], n[c]] for c in n}}

    destino = HERE / ("resultados_licenca_v3_acervo.json" if LICENCA3
                      else "resultados_datar_acervo.json")
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps({**anterior, **saida}, indent=2,
                                  ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
