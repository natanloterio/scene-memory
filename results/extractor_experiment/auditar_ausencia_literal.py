#!/usr/bin/env python3
"""A ausencia das 6 de abstencao e' de ENTIDADE ou de PROPOSICAO? Grep puro.

ZERO CHAMADA DE MODELO. Isto decide o desenho do CENSO POR SESSAO antes de
gastar: se a coisa que falta e' um substantivo que nao aparece no acervo, contar
substantivos basta; se ela e' um EVENTO sobre um substantivo que aparece muito,
contar substantivos e' cego e o alvo tem de ser a proposicao.

Uso: /home/loterio/anaconda3/bin/python3 .../auditar_ausencia_literal.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

# O termo que o GABARITO diz que falta, e o termo proposicional equivalente.
# Lido do gold_answer de cada uma, nao inventado.
CASOS = {
    "982b5123_abs": ("Sacramento", "Airbnb in Sacramento"),
    "c8090214_abs": ("iPad", "bought an iPad"),
    "gpt4_70e84552_abs": ("Peter", "cows from Peter"),
    "gpt4_93159ced_abs": ("Google", "job at Google"),
    "gpt4_c27434e8_abs": ("Porsche 991 Turbo S", "Porsche 991 Turbo S model"),
    "gpt4_fe651585_abs": ("Tom", "Tom became a parent"),
}


def sessoes_com(exemplo, termo: str) -> int:
    t = termo.lower()
    return sum(1 for u in exemplo.units if t in u.text.lower())


def main() -> None:
    exemplos, _, _ = carregar()
    linhas, cegos = {}, []
    print(f"{'pergunta':<22}{'entidade':<24}{'sessoes':>9}{'  proposicao':<28}"
          f"{'sessoes':>9}")
    for qid, (entidade, proposicao) in CASOS.items():
        n = len(exemplos[qid].units)
        a = sessoes_com(exemplos[qid], entidade)
        b = sessoes_com(exemplos[qid], proposicao)
        if a:
            cegos.append(qid)
        print(f"{qid:<22}{entidade:<24}{a:>4}/{n:<4}  {proposicao:<26}"
              f"{b:>4}/{n:<4}")
        linhas[qid] = {"entidade": entidade, "sessoes_entidade": a,
                       "proposicao": proposicao, "sessoes_proposicao": b,
                       "n": n, "cego_por_entidade": bool(a)}
    print(f"\nCEGO por entidade em {len(cegos)} de {len(CASOS)}: {cegos}")
    print("Nessas a entidade esta no acervo e o que falta e' o EVENTO sobre "
          "ela — contar substantivos nao ve' isso.")
    destino = HERE / "resultados_ausencia_literal.json"
    destino.write_text(json.dumps(
        {"casos": linhas, "cegos_por_entidade": cegos,
         "conclusao": "o alvo do censo tem de ser a PROPOSICAO, nao a entidade"},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
