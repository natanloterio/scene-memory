#!/usr/bin/env python3
"""O ACERVO INTEIRO nas outras duas rotas — o ganho de temporal e' principio?

Em temporal a curva de k e' monotonica do top-5 ao acervo: 104, 109, 114, 118.
Nao ha' joelho. O tronco le' CINCO sessoes, 9,5 mil palavras.

O QUE ISTO SEPARA: se o ganho vem de COBERTURA, a rota de contagem — pior
cobertura medida (79% no BM25 top-20) e onde subir cobertura ja' pagou +7 com
busca densa — e' a que mais ganha. Se vem da DATA, que so' temporal usa, as
outras duas nao se mexem.

UMA VARIAVEL por celula: a memoria vira o acervo inteiro. Leitor, orcamento,
raciocinio e renderizacao identicos aos de hoje em cada rota.

Previsao registrada e commitada ANTES em `previsao_acervo_rotas.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_acervo_rotas.py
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
from sonda_enumerar import extrair_resposta  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

CHARS_MAX = 700000        # cobre a maior base sem morder; guarda reportada
CONTROLE = {"tronco": 120, "contagem": 115, "recomendacao": 26}


def memoria_acervo(rota: str, exemplo, denso) -> tuple[str, bool]:
    """Todas as sessoes, na ordem do ranqueador de hoje daquela rota.

    Com o acervo inteiro a ordem deixa de SELECIONAR e passa a ser so' ordem —
    mas mante-la e' o que deixa esta celula com uma variavel so' em relacao ao
    sistema de hoje.
    """
    if rota == "contagem":
        ordem = denso.ordem(exemplo)
        top = ([exemplo.units[i] for i in ordem] if ordem is not None
               else [u for u in exemplo.units])
    else:
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
            exemplo.units, exemplo.query, len(exemplo.units))]
    texto = "\n\n".join(u.text for u in top)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    denso = S.Denso()
    juiz = S.cliente(256, False)
    saida = {}

    pedidas = [a.split("=", 1)[1] for a in sys.argv[1:]
               if a.startswith("--rota=")]
    for rota in (pedidas or ["tronco", "contagem"]):
        alvos = sorted(q for q, r in pub["rotas"].items() if r == rota)
        system, tokens, pensar = S.LEITOR[rota]
        cli = S.cliente(tokens, pensar)

        montadas = {q: memoria_acervo(rota, exemplos[q], denso) for q in alvos}
        memorias = {q: m[0] for q, m in montadas.items()}
        cortadas = sum(1 for m in montadas.values() if m[1])

        with ThreadPoolExecutor(12) as pool:
            brutas = dict(zip(alvos, pool.map(
                lambda q: L._chamar(L.CACHE_RESPOSTA, cli, system,
                                    L.user_leitor(memorias[q],
                                                  str(exemplos[q].query))),
                alvos)))
        if rota == "contagem":
            pares = {q: extrair_resposta(b) for q, b in brutas.items()}
            respostas = {q: p[0] for q, p in pares.items()}
            sem_linha = sum(1 for p in pares.values() if not p[1])
        else:
            respostas = {q: (b or "").strip() for q, b in brutas.items()}
            sem_linha = 0

        with ThreadPoolExecutor(12) as pool:
            certo = dict(zip(alvos, pool.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), alvos)))

        acerto = sum(certo.values())
        base = CONTROLE[rota]
        pal = statistics.mean(len(memorias[q].split()) for q in alvos)
        vazias = sum(1 for r in respostas.values() if not r)
        print(f"\n{rota}: {len(alvos)} perguntas, controle {base}")
        print(f"  acervo inteiro  {acerto:>4}/{len(alvos)}"
              f"  {acerto/len(alvos):>4.0%}   {acerto-base:+d}"
              f"   {pal:>7.0f} palavras   cortadas {cortadas}, vazias {vazias}"
              + (f", sem linha ANSWER {sem_linha}" if rota == "contagem" else ""))
        print("  " + ("PAGA" if acerto - base >= 3 else "MORRE: nao bate por 3"))

        n = collections.Counter()
        ca = collections.Counter()
        cd = collections.Counter()
        for q in alvos:
            cat = notas[q]["categoria"]
            n[cat] += 1
            ca[cat] += bool(pub["certo"][q])
            cd[cat] += bool(certo[q])
        for cat in sorted(n):
            print(f"    {cat:<28}{ca[cat]:>4} -> {cd[cat]:<4}"
                  f" {cd[cat]-ca[cat]:+d}   de {n[cat]}")

        saida[rota] = {"n": len(alvos), "controle": base, "acerto": acerto,
                       "palavras": round(pal), "cortadas": cortadas,
                       "vazias": vazias, "sem_linha_answer": sem_linha,
                       "certo": certo, "respostas": respostas,
                       "por_categoria": {c: [ca[c], cd[c], n[c]] for c in n}}

    # FUNDE em vez de sobrescrever. Rodar --rota=recomendacao sozinho apagou as
    # celulas de tronco e contagem que ja' estavam no arquivo, e o consolidado
    # saiu errado ate' eu recuperar do commit. Um resultado que some porque a
    # rodada seguinte foi menor e' o mesmo defeito do cache com chave incompleta.
    destino = HERE / "resultados_acervo_rotas.json"
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps({**anterior, **saida}, indent=2,
                                  ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
