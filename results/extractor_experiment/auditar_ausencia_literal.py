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
import re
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


def sessoes_com(exemplo, termo: str, palavra_inteira: bool = True) -> int:
    """Quantas sessoes contem o termo.

    PALAVRA INTEIRA POR PADRAO, e o motivo e' um erro que esta funcao cometeu.
    A primeira versao usava `termo.lower() in texto.lower()` e reportou "Tom em
    20 de 51 sessoes", do que eu concluí que a ausencia ali era de VINCULO e nao
    de termo. Contado com `\\b`, sao ZERO em 51: as 20 vinham de `custom` (23),
    `customizable` (18), `customer` (17), `tomatoes` (11), `ottoman` (6) e
    `tomorrow` (2). Nome curto dentro de palavra maior e' um artefato que atinge
    qualquer contagem de tres ou quatro letras.
    """
    if not palavra_inteira:
        return sum(1 for u in exemplo.units if termo.lower() in u.text.lower())
    padrao = re.compile(r"\b" + r"\s+".join(map(re.escape, termo.split())) +
                        r"\b", re.I)
    return sum(1 for u in exemplo.units if padrao.search(u.text))


def main() -> None:
    exemplos, _, _ = carregar()
    linhas, cegos = {}, []
    print(f"{'pergunta':<22}{'entidade':<24}{'palavra':>9}{'substr':>7}"
          f"  {'proposicao':<26}{'sessoes':>9}")
    for qid, (entidade, proposicao) in CASOS.items():
        n = len(exemplos[qid].units)
        a = sessoes_com(exemplos[qid], entidade)
        sub = sessoes_com(exemplos[qid], entidade, palavra_inteira=False)
        b = sessoes_com(exemplos[qid], proposicao)
        if a:
            cegos.append(qid)
        print(f"{qid:<22}{entidade:<24}{a:>4}/{n:<4}{sub:>7}  "
              f"{proposicao:<26}{b:>4}/{n:<4}")
        linhas[qid] = {"entidade": entidade, "sessoes_entidade": a,
                       "sessoes_entidade_substring": sub,
                       "proposicao": proposicao, "sessoes_proposicao": b,
                       "n": n, "cego_por_entidade": bool(a),
                       "artefato_de_substring": sub > a}
    artefatos = [q for q, v in linhas.items() if v["artefato_de_substring"]]
    print(f"\nCEGO por entidade em {len(cegos)} de {len(CASOS)}: {cegos}")
    print("Nessas a entidade esta no acervo e o que falta e' o EVENTO sobre "
          "ela — contar substantivos nao ve' isso.")
    print(f"ARTEFATO de substring em {len(artefatos)}: {artefatos}")
    print("A primeira versao desta sonda contava substring e reportou DOIS "
          "cegos. Um deles ('Tom', 20 de 51) era `custom`, `customer`, "
          "`tomatoes`, `ottoman` e `tomorrow`. Por palavra inteira e' ZERO.")
    destino = HERE / "resultados_ausencia_literal.json"
    destino.write_text(json.dumps(
        {"casos": linhas, "cegos_por_entidade": cegos,
         "artefato_de_substring": artefatos,
         "correcao": "a versao anterior deste arquivo dizia CEGO em 2 de 6. "
                     "Contando por palavra inteira e' 1 de 6 — so' o Google. "
                     "O 'Tom em 20 de 51' era substring dentro de custom, "
                     "customer, tomatoes, ottoman e tomorrow.",
         "conclusao": "o alvo do censo continua sendo a PROPOSICAO, porque ela "
                      "e' estritamente mais geral e cobre o caso do Google — "
                      "mas o argumento que a justificava era metade do que eu "
                      "escrevi, e a busca literal por PALAVRA INTEIRA resolve "
                      "5 das 6 sozinha, sem modelo nenhum."},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
