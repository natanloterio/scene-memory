#!/usr/bin/env python3
"""De que TIPO sao as 133 multi-sessao, e o que separa acerto de erro.

A leitura crua dos casos sugere que quase toda pergunta pede uma CONTA
(somar, subtrair, contar ocorrencias) sobre valores espalhados em sessoes
diferentes — nao um fato para recuperar. Este script mede isso em vez de
confiar na impressao, e separa duas hipoteses concorrentes:

  BUSCA     — o top-5 nao traz todas as sessoes de evidencia, e o leitor
              responde com a parte que recebeu;
  RACIOCINIO— a evidencia chega inteira e a resposta ainda erra.

As duas produzem 44%; a correcao para cada uma e' outra.
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar, cobertura  # noqa: E402

CATEGORIA = "multi-session"

# Pergunta que pede uma CONTA, nao um fato. Deliberadamente lexical e
# conservador: erra para menos, entao o numero reportado e' piso.
_CONTA = re.compile(
    r"\bhow (many|much|often|long)\b|\btotal\b|\bcombined\b|\baltogether\b"
    r"|\bin all\b|\bmore than\b|\bcompared to\b|\bdifference\b|\baverage\b"
    r"|\bsum\b|\ball the\b|\beach of\b", re.I)
_NUMERO = re.compile(r"\d")


def main() -> None:
    exemplos, notas, cru = carregar()
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA]

    tab = collections.Counter()
    conta_certo = collections.Counter()
    abst_certo = collections.Counter()
    cob_certo = collections.Counter()

    for qid in alvos:
        e = exemplos[qid]
        certo = bool(notas[qid]["certo_corretor"])
        pergunta = str(e.query)
        gold = str(e.gold_answer)

        eh_conta = bool(_CONTA.search(pergunta)) and bool(_NUMERO.search(gold))
        eh_abst = qid.endswith("_abs")
        n_ouro, n_achado, *_ = cobertura(e, cru[qid])
        completa = n_achado == n_ouro

        tab[("conta" if eh_conta else "fato")] += 1
        conta_certo[("conta" if eh_conta else "fato", certo)] += 1
        abst_certo[(eh_abst, certo)] += 1
        cob_certo[(completa, certo)] += 1

    def taxa(c, chave):
        ok = c[(chave, True)]
        n = ok + c[(chave, False)]
        return f"{ok}/{n} = {ok/n:.0%}" if n else "-"

    print(f"{CATEGORIA}: {len(alvos)} perguntas\n")
    print("A. a pergunta pede uma CONTA ou um FATO?")
    for k in ("conta", "fato"):
        print(f"   {k:<6} {tab[k]:>4} perguntas   acerto {taxa(conta_certo, k)}")

    print("\nB. perguntas de ABSTENCAO (gabarito = 'nao da para saber')")
    for k, rot in ((True, "abstencao"), (False, "respondivel")):
        print(f"   {rot:<12} acerto {taxa(abst_certo, k)}")

    print("\nC. o top-5 trouxe TODAS as sessoes de evidencia?")
    for k, rot in ((True, "cobertura completa"), (False, "cobertura parcial")):
        print(f"   {rot:<20} acerto {taxa(cob_certo, k)}")


if __name__ == "__main__":
    main()
