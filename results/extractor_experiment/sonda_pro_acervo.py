#!/usr/bin/env python3
"""O LEITOR PRO sobre o ACERVO em temporal — fechando um buraco de raciocinio meu.

Eu escrevi tres vezes nesta sessao que a alavanca do leitor estava "bloqueada por
acesso". Isso e' verdade para o gemini-3-pro (404 em global e us-central1,
verificado) e FALSO para o gemini-2.5-pro, que responde. Eu o descartei como
"geracao anterior e ja' perdeu" — mas aquela medicao rodou sobre a memoria de
TOP-K, e a condicao de memoria ja' inverteu veredito quatro vezes hoje.

Descartar sem medir na condicao nova e' o erro que esta bancada registra como o
mais caro dela.

UMA VARIAVEL: o modelo. Memoria, prompt, raciocinio e corretor identicos.

Previsao registrada e commitada ANTES em `previsao_pro_acervo.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_pro_acervo.py [--pool=3]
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
from sonda_acervo_rotas import memoria_acervo  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402

from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO_PRO = "vertex:gemini-2.5-pro"
TOKENS = 8192
# --rota= escolhe a rota. O pro em preferencia foi medido uma vez (-5) sobre
# top-5; sobre o acervo, nunca.
ROTA = next((a.split("=", 1)[1] for a in sys.argv[1:]
             if a.startswith("--rota=")), "temporal")
CONTROLE = {"temporal": 118, "recomendacao": 28}[ROTA]
POOL = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                 if a.startswith("--pool=")), "3"))

# --tela roda so' nas perguntas que o flash ERRA. E' assimetrica e vai declarada:
# um resultado ruim mata o braco (se o pro nao conserta nem as erradas, nao ha'
# o que medir nas 112 certas); um resultado bom NAO e' o braco, e' licenca para
# rodar as 129 e medir o saldo. Mesmo desenho da tela do conferente v2.
#
# A razao de existir e' cota: o gemini-2.5-pro devolve 429 com 3 threads de 79
# mil palavras. Chamada pequena passa — o teto e' de TOKEN por minuto.
TELA = "--tela" in sys.argv

# --cats=a,b roda so' nas categorias pedidas. Existe para uma pergunta precisa e
# barata: a rota temporal carrega 4 perguntas de single-session-user e 6 de
# multi-session. User esta EMPATADO com a Mastra em 67 e a unica errada dele
# nesta rota e' uma das duas que o pro conserta; multi-session SUPERA por 2 e
# pode perder isso. Dez chamadas decidem se o pro na rota temporal ganha um
# indicador ou troca um pelo outro — as 119 de temporal-reasoning nao mudam
# indicador nenhum, porque temporal esta 11 atras de qualquer jeito.
CATS = [c for a in sys.argv[1:] if a.startswith("--cats=")
        for c in a.split("=", 1)[1].split(",")]
FIXA_MIN = 4          # das 17 erradas, o minimo para valer a rodada inteira


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = (json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"] if ROTA == "temporal"
        else json.loads((HERE / "resultados_acervo_rotas.json").read_text(
            encoding="utf-8"))[ROTA]["certo"])
    alvos = sorted(q for q, r in pub["rotas"].items() if r == ROTA)
    if TELA:
        alvos = [q for q in alvos if not base.get(q)]
    if CATS:
        alvos = [q for q in alvos if notas[q]["categoria"] in CATS]

    memorias = {}
    for q in alvos:
        if ROTA == "temporal":
            m = memoria_k(exemplos[q], cru[q], 0)
            if m is not None:
                memorias[q] = m[0]
        else:
            memorias[q] = memoria_acervo(ROTA, exemplos[q], S.Denso())[0]
    qids = sorted(memorias)
    print(f"rota {ROTA}: {len(alvos)} perguntas, controle (flash) {CONTROLE}")
    print(f"  leitor {MODELO_PRO}, {POOL} threads")

    cli = set_token_budget(make_client(MODELO_PRO), TOKENS)
    cli.think = True
    with ThreadPoolExecutor(POOL) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   S.LEITOR[ROTA][0]) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(4) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in alvos:
        certo.setdefault(q, False)

    total = sum(certo.values())
    vazias = sum(1 for r in respostas.values() if not r)
    if TELA:
        print(f"\n  TELA nas {len(alvos)} que o flash erra: o pro acerta {total}")
        print(f"  barra declarada: >= {FIXA_MIN} para valer a rodada inteira")
        print("  " + ("LICENCA PARA RODAR AS 129" if total >= FIXA_MIN
                      else "MORRE AQUI"))
        for q in alvos:
            if certo[q]:
                print(f"    consertou {q}: {str(exemplos[q].query)[:80]}")
        destino = HERE / "resultados_pro_tela.json"
        destino.write_text(json.dumps(
            {"n": len(alvos), "acertou": total, "barra": FIXA_MIN,
             "certo": certo, "respostas": respostas}, indent=2,
            ensure_ascii=False), encoding="utf-8")
        print(f"\nescrito em {destino.name}")
        return
    print(f"\n  pro   {total:>4}/{len(alvos)}  {total/len(alvos):>4.0%}"
          f"   {total-CONTROLE:+d} vs flash   vazias {vazias}")
    # a linha de previsao segue a ROTA. Rodando --rota=recomendacao ela imprimia
    # a previsao de temporal — o numero medido estava certo, o rotulo ao lado
    # nao, e rotulo errado ao lado de numero certo e' como se le' a tabela errada.
    print("  previsao " + ("118, faixa 108-126" if ROTA == "temporal"
                           else "27, faixa 22-30"))
    print("  " + ("PAGA" if total > CONTROLE else "MORRE: o pro nao rende"))
    viram = [q for q in alvos if certo[q] and not base.get(q)]
    caem = [q for q in alvos if not certo[q] and base.get(q)]
    print(f"  viraram {len(viram)}, quebraram {len(caem)}")

    n = collections.Counter()
    a = collections.Counter()
    b = collections.Counter()
    for q in alvos:
        c = notas[q]["categoria"]
        n[c] += 1
        a[c] += bool(base.get(q))
        b[c] += bool(certo[q])
    for c in sorted(n):
        print(f"    {c:<28}{a[c]:>4} -> {b[c]:<4} {b[c]-a[c]:+d}   de {n[c]}")

    destino = HERE / (f"resultados_pro_{ROTA}.json" if ROTA != "temporal"
                      else "resultados_pro_cats.json" if CATS
                      else "resultados_pro_acervo.json")
    destino.write_text(json.dumps(
        {"modelo": MODELO_PRO, "controle": CONTROLE, "total": total,
         "n": len(alvos), "vazias": vazias, "viraram": viram, "quebraram": caem,
         "certo": certo, "respostas": respostas}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
