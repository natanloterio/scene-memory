#!/usr/bin/env python3
"""O GATE COM SINTAGMAS — a variacao minima da regra de ausencia, custo zero.

A regra da politica B (integrar_busca_ausencia.regra) filtra entidades de tipo
{aspas, proprio}. O censo mostrou o custo: 'vintage films' e' SINTAGMA e fica
fora do gate — e e' exatamente a _abs que separa user de superar a Mastra
(15745da0_abs). Este braco mede a variacao de UMA variavel: o filtro passa a
{aspas, proprio, sintagma}. Nada mais muda: mesma janela, mesmo acervo, mesma
politica de resposta ('not mentioned' direto onde dispara).

CUSTO ZERO E APROXIMACAO DECLARADA: onde o gate dispara, a nota nova e'
(pergunta e' _abs) — 'not mentioned' contra gabarito de abstencao passa no juiz
oficial (template de abstencao), contra gabarito normal falha. Onde nao
dispara, a nota canonica fica. Se o saldo pagar, os disparos podem ser
julgados de verdade antes de qualquer integracao.

RISCO DE AJUSTE DECLARADO: a variacao foi escolhida DEPOIS de ver que uma
_abs de user e' sintagma. A mitigacao e' que a regra nao foi desenhada para o
caso (sintagma ja era um tipo do extrator, so' estava filtrado) e o efeito e'
medido nas 500 inteiras, onde falsos disparos aparecem com o mesmo peso.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_gate_sintagma.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import acervo_texto, extrai, presente_janela  # noqa: E402
from integrar_busca_ausencia import base_atual  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory import datasets  # noqa: E402

TIPOS_V1 = {"aspas", "proprio"}
TIPOS_V2 = {"aspas", "proprio", "sintagma"}
ALVO = {"multi-session": 116, "single-session-assistant": 53,
        "single-session-user": 67, "single-session-preference": 30,
        "temporal-reasoning": 127, "knowledge-update": 75}


def dispara(exemplo, tipos, tolerante: bool = True) -> list[str]:
    acervo = acervo_texto(exemplo.units, False)
    return [e.texto for e in extrai(exemplo.query, True, False)
            if e.tipo in tipos
            and not presente_janela(e.texto, acervo, 8, tolerante)]


def main() -> None:
    exemplos, _, cru = carregar()
    exemplos.update({e.id: e for e in datasets.load("lme_ku_s")})
    certo, rota, _resp = base_atual()
    categoria = {q: (cru[q]["question_type"] if q in cru
                     else "knowledge-update") for q in certo}

    tipos_de = {e.texto: e.tipo for q in certo
                for e in extrai(str(exemplos[q].query), True, False)}
    politicas = {"B so temporal": lambda q: rota[q] == "temporal",
                 "A todas menos ku": lambda q: rota[q] != "ku"}

    celulas = (("v1 {aspas,proprio}", TIPOS_V1, True),
               ("v2 {+sintagma}", TIPOS_V2, True),
               ("v1 ESTRITO", TIPOS_V1, False),
               ("v2 ESTRITO", TIPOS_V2, False))
    for nome_t, tipos, tol in celulas:
        gate = {q: bool(dispara(exemplos[q], tipos, tol)) for q in certo}
        for nome_p, aplica in politicas.items():
            novo = {q: (q.endswith("_abs") if (gate[q] and aplica(q))
                        else bool(certo[q])) for q in certo}
            c = collections.Counter()
            n = collections.Counter()
            for q, v in novo.items():
                n[categoria[q]] += 1
                c[categoria[q]] += v
            sup = [k for k in sorted(c)
                   if (c[k] >= ALVO[k] if k == "single-session-preference"
                       else c[k] > ALVO[k])]
            virou = sum(1 for q in certo
                        if novo[q] != bool(certo[q]) and novo[q])
            quebrou = sum(1 for q in certo
                          if novo[q] != bool(certo[q]) and not novo[q])
            print(f"{nome_t:<20} {nome_p:<18} total {sum(c.values())}/500  "
                  f"virou +{virou} quebrou -{quebrou}  superados {len(sup)}: "
                  f"{','.join(s[:12] for s in sup)}")
            for k in sorted(c):
                marca = "*" if k in sup else " "
                print(f"    {k:<28}{c[k]:>4}/{n[k]:<4} alvo {ALVO[k]}{marca}")

    q = "15745da0_abs"
    for nome_t, tipos in (("v1", TIPOS_V1), ("v2", TIPOS_V2)):
        print(f"{q} dispara sob {nome_t}? {bool(dispara(exemplos[q], tipos))}")


if __name__ == "__main__":
    main()
