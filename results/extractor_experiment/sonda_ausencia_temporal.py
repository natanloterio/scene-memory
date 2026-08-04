#!/usr/bin/env python3
"""A ROTA TEMPORAL COM O GATE DE AUSENCIA — a politica B integrada, julgada.

O gate v1 (integrar_busca_ausencia.regra, verbatim) dispara em 4 perguntas da
rota temporal canonica — todas _abs, todas erradas hoje. Onde dispara, a
resposta vira 'not mentioned' SEM leitor; onde nao, a resposta canonica fica.
Os 4 disparos sao julgados DE VERDADE pelo juiz oficial; as demais notas vem
pagas da passada canonica. Escreve a celula nova da rota temporal no formato
que estado_atual.py consome.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_ausencia_temporal.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from integrar_busca_ausencia import regra  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

RESPOSTA_GATE = "not mentioned"


def main() -> None:
    exemplos, notas, cru = carregar()
    base = json.loads((HERE / "resultados_e2e_canonica.json").read_text(
        encoding="utf-8"))
    alvos = sorted(q for q, r in base["rotas"].items() if r == "temporal")

    disparos = [q for q in alvos if regra(exemplos[q])]
    print(f"rota temporal: {len(alvos)} perguntas, gate dispara em "
          f"{len(disparos)}: {disparos}")

    juiz = S.cliente(256, False)
    certo, respostas = {}, {}
    for q in alvos:
        if q in disparos:
            respostas[q] = RESPOSTA_GATE
            certo[q] = CO.nota_oficial(L._chamar(
                L.CACHE_NOTA, juiz, "",
                CO.prompt_oficial(notas[q]["categoria"] if q in notas
                                  else cru[q]["question_type"],
                                  str(exemplos[q].query),
                                  str(exemplos[q].gold_answer),
                                  RESPOSTA_GATE,
                                  abstention=q.endswith("_abs"))))
        else:
            respostas[q] = base["respostas"][q]
            certo[q] = bool(base["certo"][q])

    antes = sum(bool(base["certo"][q]) for q in alvos)
    depois = sum(certo.values())
    julgados = {q: certo[q] for q in disparos}
    print(f"  disparos julgados pelo juiz oficial: {julgados}")
    print(f"  rota temporal: {antes}/{len(alvos)} -> {depois}/{len(alvos)} "
          f"({depois - antes:+d})")

    (HERE / "resultados_ausencia_temporal.json").write_text(json.dumps({
        "n": len(alvos), "antes": antes, "depois": depois,
        "disparos": disparos, "disparos_certos": julgados,
        "certo": certo, "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("escrito em resultados_ausencia_temporal.json")


if __name__ == "__main__":
    main()
