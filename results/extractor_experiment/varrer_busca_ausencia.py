#!/usr/bin/env python3
"""Fronteira do braco "verificar ausencia com busca". Sem LLM.

Varre o espaco de desenho em quatro eixos e reporta a contabilidade declarada
em previsao_busca_ausencia.json:
  ganho = das 10 _abs hoje erradas, em quantas dispara
  custo = das 361 nao-_abs hoje certas, em quantas dispara

Eixos:
  acervo   : todo o texto  |  so' os turnos do usuario
  entidade : aspas+proprio |  + sintagma nominal
  casamento: literal | plural ok | janela de N palavras (tolerante a prefixo)
  rota     : todas | fora de recomendacao/preferencia
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import (acervo_texto, extrai, presente,  # noqa: E402
                            presente_janela)
from olhar_multissessao import carregar  # noqa: E402

SISTEMA = HERE / "resultados_sistema.json"
SAIDA = HERE / "resultados_busca_ausencia_fronteira.json"

ACERVOS = [("tudo", False), ("so-usuario", True)]
ENTIDADES = [("nome", {"aspas", "proprio"}), ("nome+sintagma", None)]
CASAMENTOS = [("literal", ("frase", "estrito")), ("plural", ("frase", "frouxo")),
              ("janela8", ("janela", 8)), ("janela999", ("janela", 999))]
ROTAS = [("todas", None), ("sem-recomendacao", {"recomendacao", "preferencia"})]


def falta(ents, acervo, tipos, casamento):
    modo, arg = casamento
    fora = []
    for e in ents:
        if tipos is not None and e.tipo not in tipos:
            continue
        ok = (presente(e.texto, acervo, arg) if modo == "frase"
              else presente_janela(e.texto, acervo, arg))
        if not ok:
            fora.append(e.texto)
    return fora


def main() -> None:
    exemplos, _, _ = carregar()
    bruto = json.loads(SISTEMA.read_text(encoding="utf-8"))
    certo, rotas = bruto["certo"], bruto["rotas"]
    qids = sorted(certo)

    print("preparando acervos e entidades...", flush=True)
    acervo = {(q, so): acervo_texto(exemplos[q].units, so)
              for q in qids for _, so in ACERVOS}
    ents = {q: extrai(exemplos[q].query, True, False) for q in qids}

    e_abs = {q: q.endswith("_abs") for q in qids}
    linhas, detalhe = [], {}

    for (na, so), (ne, tipos), (nc, casa) in itertools.product(
            ACERVOS, ENTIDADES, CASAMENTOS):
        base = {q: falta(ents[q], acervo[(q, so)], tipos, casa) for q in qids}
        base = {q: v for q, v in base.items() if v}
        for nr, excl in ROTAS:
            det = ({q: v for q, v in base.items() if rotas.get(q) not in excl}
                   if excl else dict(base))
            ganho = [q for q in det if e_abs[q] and not certo[q]]
            custo = [q for q in det if not e_abs[q] and certo[q]]
            em_abs = [q for q in det if e_abs[q]]
            t_disp = [q for q in det if rotas.get(q) == "temporal"]
            nome = f"{na}/{ne}/{nc}/{nr}"
            linhas.append((nome, len(det), len(em_abs), len(ganho), len(custo),
                           len(ganho) - len(custo),
                           len(em_abs) / len(det) if det else 0.0,
                           len(t_disp),
                           len([q for q in t_disp if e_abs[q]])))
            detalhe[nome] = {
                "disparos": len(det), "em_abs": len(em_abs),
                "ganho": len(ganho), "custo": len(custo),
                "liquido": len(ganho) - len(custo),
                "quais_ganho": sorted(ganho), "quais_custo": sorted(custo),
            }

    linhas.sort(key=lambda x: -x[5])
    cab = (f"{'acervo/entidade/casamento/rota':<44}{'disp':>5}{'/24':>5}"
           f"{'ganho':>7}{'custo':>7}{'liq':>6}{'prec':>7}{'temp d/abs':>12}")
    print("\n" + cab)
    print("-" * len(cab))
    for nome, d, a, g, c, l, p, td, ta in linhas:
        print(f"{nome:<44}{d:>5}{a:>5}{g:>7}{c:>7}{l:>6}{p:>7.2f}"
              f"{f'{td}/{ta}':>12}")

    SAIDA.write_text(json.dumps(detalhe, indent=2, ensure_ascii=False),
                     encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
