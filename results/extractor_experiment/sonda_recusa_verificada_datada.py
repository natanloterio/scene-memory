#!/usr/bin/env python3
"""RECUSA VERIFICADA v2 — a re-pergunta vai para a config DATADA.

O v1 validou o mecanismo (recusa so vale confirmada pelo gate) e ficou no
piso: as 3 falsas restantes sao duracoes derivadas de datas e a memoria da
rota contagem nao tem datas. Aqui as MESMAS 8 nao-confirmadas sao
re-perguntadas na config da rota temporal (memoria_k k=0 datada +
SYSTEM_PROJETO + raciocinio) — a unica que carrega as datas.

Previsao commitada ANTES em previsao_recusa_verificada_datada.json.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_recusa_verificada_datada.py
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

REC = re.compile(r"not mentioned|do not mention|does not mention|not enough|"
                 r"cannot determine|no record|^unknown\.?$", re.I)
TOKENS = 8192


def main() -> None:
    exemplos, notas, cru = carregar()
    base = json.loads((HERE / "resultados_e2e_canonica.json").read_text(
        encoding="utf-8"))
    v1 = json.loads((HERE / "resultados_recusa_verificada.json").read_text(
        encoding="utf-8"))
    nao_conf = v1["nao_confirmadas"]
    print(f"re-perguntando na config DATADA as {len(nao_conf)} "
          f"nao-confirmadas do v1: {nao_conf}")

    cli = S.cliente(TOKENS, True)
    novas = {}
    for q in nao_conf:
        m = memoria_k(exemplos[q], cru[q], 0)
        if m is None:
            novas[q] = base["respostas"][q]
            continue
        bruto = L._chamar(L.CACHE_RESPOSTA, cli, SYSTEM_PROJETO,
                          L.user_leitor(m[0], str(exemplos[q].query)))
        resposta = (bruto or "").strip()
        novas[q] = (base["respostas"][q]
                    if REC.search(resposta) else resposta)

    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(8) as pool:
        notas_novas = dict(zip(nao_conf, pool.map(
            lambda q: CO.nota_oficial(L._chamar(
                L.CACHE_NOTA, juiz, "",
                CO.prompt_oficial(notas[q]["categoria"],
                                  str(exemplos[q].query),
                                  str(exemplos[q].gold_answer), novas[q],
                                  abstention=q.endswith("_abs")))), nao_conf)))

    certo = {q: bool(base["certo"][q]) for q in nao_conf}
    depois = {q: bool(notas_novas[q]) for q in nao_conf}
    ganhou = sorted(q for q in nao_conf if depois[q] and not certo[q])
    perdeu = sorted(q for q in nao_conf if certo[q] and not depois[q])
    saldo = len(ganhou) - len(perdeu)
    total_novo = 465 + saldo

    por_cat = {}
    for q in nao_conf:
        c = notas[q]["categoria"]
        por_cat[c] = por_cat.get(c, 0) + (depois[q] - certo[q])
    print(f"\n  viradas: ganhou {len(ganhou)}, perdeu {len(perdeu)} "
          f"(saldo {saldo:+d}; total {total_novo}/500)")
    for q in ganhou:
        print(f"    +{q}  ({notas[q]['categoria']})  R: {novas[q][:70]}")
    for q in perdeu:
        print(f"    -{q}  ({notas[q]['categoria']})  R: {novas[q][:70]}")
    print(f"  delta por categoria: {por_cat}")
    multi_novo = 118 + por_cat.get("multi-session", 0)
    print(f"  barra de integracao: total >= 467 e multi >= 117 -> "
          f"{'INTEGRA' if total_novo >= 467 and multi_novo >= 117 else 'NAO integra'}")

    (HERE / "resultados_recusa_verificada_datada.json").write_text(json.dumps({
        "nao_confirmadas": nao_conf, "ganhou": ganhou, "perdeu": perdeu,
        "saldo": saldo, "total_novo": total_novo,
        "delta_por_categoria": por_cat,
        "respostas_novas": novas,
        "certo_depois": depois,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_recusa_verificada_datada.json")


if __name__ == "__main__":
    main()
