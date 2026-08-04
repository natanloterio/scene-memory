#!/usr/bin/env python3
"""Quem fica fora de alcance no teto das 133 — e quanto e' defeito do MEDIDOR.

As etiquetas sao as de `previsao_teto_quatro.json`, reusadas verbatim pela
previsao do teto_multi_133 ("classificados M1-M4 como no teto_quatro"):

  M1  gabarito RUBRICA: descreve uma preferencia em vez de afirmar um valor.
  M2  pergunta _abs: gabarito pede abstencao e o prompt do leitor nao da licenca.
  M3  desacordo a favor: substring_match_relaxed diz certo, corretor diz errado.
  M4  furo conhecido do corretor — etiquetado por leitura, entra por M4_MANUAL.

Uso: /home/loterio/anaconda3/bin/python3 .../auditar_teto_multi.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

RUBRICA = re.compile(r"\b(would|might|may|do)( not)? (prefer|appreciate)\b", re.I)
# Preenchido DEPOIS de ler os casos, como no auditar_teto_quatro — e com a mesma
# regra do precedente: caso defensavel para o corretor NAO entra, para nao
# inflar a conta de medidor a meu favor.
#
# LIDOS os 9 casos S da rodada de 2026-08-04: TODOS sao numero errado contra
# gabarito numerico (3 vs 2, 5 vs 2, 7 vs 10...), com o corretor recusando
# corretamente. Nenhum caso de anti-espingarda ou de resposta que afirma o ouro
# com detalhe a mais. M4 = 0 por leitura, nao por omissao.
M4_MANUAL: set[str] = set()


def etiquetas(qid: str, gold: str, certo: bool, casador: bool) -> list[str]:
    tags = []
    if RUBRICA.search(gold):
        tags.append("M1")
    if qid.endswith("_abs"):
        tags.append("M2")
    if casador and not certo:
        tags.append("M3")
    if qid in M4_MANUAL:
        tags.append("M4")
    return tags


def main() -> None:
    licenca = "--licenca" in sys.argv
    exemplos, _, _ = carregar()
    nome = ("resultados_teto_multi_licenca" if licenca
            else "resultados_teto_multi_133")
    d = json.loads((HERE / f"{nome}.json").read_text(encoding="utf-8"))
    erradas = sorted(q for q, v in d["certo"].items() if not v)
    conta = {"M1": 0, "M2": 0, "M3": 0, "M4": 0, "S": 0}
    print(f"multi-session: teto {d['teto']}/{d['n']} = {d['teto']/d['n']:.0%}, "
          f"hoje {d['hoje']}/{d['n']} = {d['hoje']/d['n']:.0%}, "
          f"fora de alcance {len(erradas)}")
    for q in erradas:
        gold = str(exemplos[q].gold_answer)
        tags = etiquetas(q, gold, d["certo"][q], d["matcher_por_pergunta"][q])
        for t in tags:
            conta[t] += 1
        if not tags:
            conta["S"] += 1
        print(f"\n--- {q}  [{','.join(tags) or 'S'}]  rota={d['rota'][q]}"
              f"  hoje={'ok' if d['hoje_por_pergunta'].get(q) else 'erro'}")
        print(f"P: {str(exemplos[q].query)[:220]}")
        print(f"G: {gold[:320]}")
        print(f"R: {d['respostas'][q][:320]}")
    uniao = sum(1 for q in erradas
                if etiquetas(q, str(exemplos[q].gold_answer),
                             d["certo"][q], d["matcher_por_pergunta"][q]))
    resumo = {
        "fora_de_alcance": len(erradas), "M1": conta["M1"], "M2": conta["M2"],
        "M3": conta["M3"], "M4": conta["M4"], "so_sistema": conta["S"],
        "medidor_uniao": uniao,
        "fracao_medidor": uniao / len(erradas) if erradas else 0.0,
        "por_rota_fora": {r: sum(1 for q in erradas if d["rota"][q] == r)
                          for r in ("contagem", "projeto")},
    }
    print(f"\nRESUMO  fora {resumo['fora_de_alcance']}   "
          f"M1 {conta['M1']} M2 {conta['M2']} M3 {conta['M3']} M4 {conta['M4']}   "
          f"medidor {uniao} = {resumo['fracao_medidor']:.0%}   "
          f"so' sistema {conta['S']}")
    (HERE / f"{nome}_auditoria.json").write_text(
        json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
