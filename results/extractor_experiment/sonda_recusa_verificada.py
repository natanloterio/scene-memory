#!/usr/bin/env python3
"""RECUSA VERIFICADA na rota contagem — o espelho do gate de ausencia.

Em 682d4a1 o gate passou a CRIAR recusas certas na rota temporal. Aqui ele
passa a VETAR recusas na rota contagem: recusa mantida so' quando o gate
(com sintagmas, que confirma bem embora gere mal — braco 34) encontra uma
ausencia; recusa nao-confirmada e' re-perguntada SEM licenca. Se a
re-pergunta tambem recusar, a recusa fica (mecanico, sem gabarito).

Previsao commitada ANTES em previsao_recusa_verificada.json.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_recusa_verificada.py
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
from sonda_acervo_rotas import memoria_acervo  # noqa: E402
from sonda_enumerar import SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402
from sonda_gate_sintagma import dispara  # noqa: E402

REC = re.compile(r"not mentioned|do not mention|does not mention|not enough|"
                 r"cannot determine|no record", re.I)
CONFIRMADOR = {"aspas", "proprio", "sintagma"}
TOKENS = 8192


def main() -> None:
    exemplos, notas, cru = carregar()
    base = json.loads((HERE / "resultados_e2e_canonica.json").read_text(
        encoding="utf-8"))
    alvos = sorted(q for q, r in base["rotas"].items() if r == "contagem")
    recusas = [q for q in alvos if REC.search(base["respostas"][q] or "")]
    nao_conf = [q for q in recusas
                if not dispara(exemplos[q], CONFIRMADOR)]
    print(f"rota contagem: {len(alvos)} perguntas, {len(recusas)} recusas, "
          f"{len(nao_conf)} NAO confirmadas -> re-pergunta: {nao_conf}")

    denso = S.Denso()
    cli = S.cliente(TOKENS, True)
    novas, sem_linha = {}, 0
    for q in nao_conf:
        m = memoria_acervo("contagem", exemplos[q], denso)
        bruto = L._chamar(L.CACHE_RESPOSTA, cli, SYSTEM_ENUMERAR_V2,
                          L.user_leitor(m[0], str(exemplos[q].query)))
        resposta, tinha = extrair_resposta(bruto)
        sem_linha += 0 if tinha else 1
        resposta = (resposta or "").strip()
        # se a re-pergunta TAMBEM recusa, a recusa original fica — mecanico.
        novas[q] = (base["respostas"][q] if REC.search(resposta)
                    else resposta)

    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(8) as pool:
        notas_novas = dict(zip(nao_conf, pool.map(
            lambda q: CO.nota_oficial(L._chamar(
                L.CACHE_NOTA, juiz, "",
                CO.prompt_oficial(notas[q]["categoria"],
                                  str(exemplos[q].query),
                                  str(exemplos[q].gold_answer), novas[q],
                                  abstention=q.endswith("_abs")))), nao_conf)))

    certo = {q: bool(base["certo"][q]) for q in alvos}
    depois = dict(certo)
    for q in nao_conf:
        depois[q] = bool(notas_novas[q])

    ganhou = sorted(q for q in nao_conf if depois[q] and not certo[q])
    perdeu = sorted(q for q in nao_conf if certo[q] and not depois[q])
    convertidas_falsas = [q for q in ganhou]
    print(f"\n  guarda: sem linha ANSWER nas re-perguntas: {sem_linha}")
    print(f"  rota contagem: {sum(certo.values())}/{len(alvos)} -> "
          f"{sum(depois.values())}/{len(alvos)} "
          f"({sum(depois.values()) - sum(certo.values()):+d})")
    print(f"  viradas: ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    for q in ganhou:
        print(f"    +{q}  ({notas[q]['categoria']})  R: {novas[q][:60]}")
    for q in perdeu:
        print(f"    -{q}  ({notas[q]['categoria']})  R: {novas[q][:60]}")
    print(f"  barra do mecanismo (>= 2 falsas convertidas): "
          f"{'PASSA' if len(convertidas_falsas) >= 2 else 'MORRE'}")

    (HERE / "resultados_recusa_verificada.json").write_text(json.dumps({
        "n_rota": len(alvos), "recusas": recusas,
        "nao_confirmadas": nao_conf, "sem_linha_answer": sem_linha,
        "antes_rota": sum(certo.values()), "depois_rota": sum(depois.values()),
        "ganhou": ganhou, "perdeu": perdeu,
        "respostas_novas": novas,
        "certo_depois": {q: depois[q] for q in alvos},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_recusa_verificada.json")


if __name__ == "__main__":
    main()
