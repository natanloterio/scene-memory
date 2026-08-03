#!/usr/bin/env python3
"""Nas 24 perguntas de abstencao: falta o TERMO ou falta o VINCULO?

A distincao decide o braco. Se o termo que a pergunta nomeia simplesmente nao
ocorre no acervo, uma busca literal resolve. Se o termo ocorre e o que falta e'
a proposicao que liga o termo ao evento ('Google' esta la', 'job at Google' nao),
nenhuma busca por entidade ve a ausencia — e a verificacao volta a ser trabalho
de modelo.

Conta de dois jeitos de proposito: PALAVRA INTEIRA e SUBSTRING. Para nome curto
os dois divergem muito ('tom' casa tomorrow, tomato, custom, automatic) e a
diferenca inverte a classificacao.

Zero chamadas de modelo.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import acervo_texto, extrai, normaliza  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

SISTEMA = HERE / "resultados_sistema.json"
SAIDA = HERE / "resultados_censo_termo_ou_vinculo.json"

# o termo que o GABARITO diz faltar, transcrito da propria frase do gabarito.
# ('...' = o gabarito nao nomeia coisa nenhuma, so' um valor a calcular)
TERMO_DO_GABARITO = {
    "0862e8bf_abs": ["hamster"],
    "09ba9854_abs": [],                       # falta o preco do onibus
    "15745da0_abs": ["vintage films"],
    "19b5f2b3_abs": ["Korea"],
    "2311e44b_abs": [],                       # falta o numero de paginas
    "29f2956b_abs": ["violin"],
    "60bf93ed_abs": ["iPad case"],
    "6456829e_abs": ["chili peppers"],
    "80ec1f4f_abs": [],                       # falta visita a museu em dezembro
    "88432d0a_abs": ["egg tarts"],
    "982b5123_abs": ["Sacramento"],
    "a96c20ee_abs": ["undergrad course research project"],
    "ba358f49_abs": [],                       # falta a idade da Rachel e a data
    "bc8a6e93_abs": ["uncle"],
    "c8090214_abs": ["iPad"],
    "e5ba910e_abs": ["iPad"],
    "edced276_abs": ["Seattle"],
    "eeda8a6d_abs": ["30-gallon tank"],
    "f4f1d8a4_abs": ["dad"],
    "gpt4_372c3eed_abs": [],                  # falta os anos de mestrado
    "gpt4_70e84552_abs": ["Peter", "cows"],
    "gpt4_93159ced_abs": ["Google"],
    "gpt4_c27434e8_abs": ["Porsche 991 Turbo S"],
    "gpt4_fe651585_abs": ["Tom"],
}


def conta(termo: str, acervo: str) -> tuple[int, int]:
    """(palavra inteira, substring) do termo normalizado no acervo normalizado."""
    alvo = normaliza(termo).strip()
    if not alvo:
        return 0, 0
    inteira = len(re.findall(rf" {re.escape(alvo)} ", acervo))
    sub = len(re.findall(re.escape(alvo.replace(" ", " ")), acervo))
    # substring de verdade: sem exigir fronteira
    sub = acervo.count(alvo)
    return inteira, sub


def main() -> None:
    exemplos, _, _ = carregar()
    certo = json.loads(SISTEMA.read_text(encoding="utf-8"))["certo"]
    abs_ = sorted(TERMO_DO_GABARITO)

    saida, contagem = {}, {"termo": [], "vinculo": [], "sem_termo": []}
    for q in abs_:
        acervo = acervo_texto(exemplos[q].units, False)
        termos = TERMO_DO_GABARITO[q]
        medidas = {t: conta(t, acervo) for t in termos}
        if not termos:
            classe = "sem_termo"
        elif all(m[0] > 0 for m in medidas.values()):
            classe = "vinculo"
        else:
            classe = "termo"
        contagem[classe].append(q)
        saida[q] = {"classe": classe, "hoje_certa": certo[q],
                    "pergunta": exemplos[q].query,
                    "termos": {t: {"palavra_inteira": m[0], "substring": m[1]}
                               for t, m in medidas.items()}}

    print(f"{'qid':<22}{'classe':<10}{'hoje':<6}termos (inteira / substring)")
    print("-" * 96)
    for q in abs_:
        s = saida[q]
        det = "  ".join(f"{t!r}: {m['palavra_inteira']}/{m['substring']}"
                        for t, m in s["termos"].items()) or "(nenhum)"
        print(f"{q:<22}{s['classe']:<10}{'ok' if s['hoje_certa'] else 'ERRA':<6}{det}")

    print()
    for classe in ("termo", "vinculo", "sem_termo"):
        qs = contagem[classe]
        erradas = [q for q in qs if not certo[q]]
        print(f"{classe:<10} {len(qs):>2} das 24   |  {len(erradas):>2} das 10 "
              f"hoje erradas: {sorted(erradas)}")

    SAIDA.write_text(json.dumps({"por_pergunta": saida, "contagem": contagem},
                                indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
