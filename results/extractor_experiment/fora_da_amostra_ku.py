#!/usr/bin/env python3
"""A regra de busca aplicada a knowledge-update, que nao foi olhada ao desenha-la.

O desenho inteiro (que entidade extrair, que casamento usar, que rota excluir)
saiu de olhar as 422. As 78 de KU sao a unica populacao disponivel que nao
entrou nessa escolha. Se o custo explodir aqui, o +3 nas 422 e' ajuste.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import acervo_texto, extrai, presente_janela  # noqa: E402
from scene_memory import datasets  # noqa: E402

CAMPEA = HERE / "resultados_ku_combinado.json"
SAIDA = HERE / "resultados_busca_ausencia_ku.json"


def regra(exemplo) -> list[str]:
    acervo = acervo_texto(exemplo.units, False)
    return [e.texto for e in extrai(exemplo.query, True, False)
            if e.tipo in {"aspas", "proprio"}
            and not presente_janela(e.texto, acervo, 8)]


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_ku_s")}
    certo = json.loads(CAMPEA.read_text(encoding="utf-8"))["certo"]

    disparos = {q: f for q in sorted(exemplos) if (f := regra(exemplos[q]))}
    e_abs = {q: q.endswith("_abs") for q in exemplos}

    ganho = [q for q in disparos if e_abs[q] and not certo.get(q, False)]
    custo = [q for q in disparos if not e_abs[q] and certo.get(q, False)]
    em_abs = [q for q in disparos if e_abs[q]]

    print(f"KU: {len(exemplos)} perguntas, {sum(e_abs.values())} de abstencao, "
          f"campea acerta {sum(certo.values())}")
    print(f"disparos: {len(disparos)}  em _abs: {len(em_abs)}  "
          f"ganho: {len(ganho)}  custo: {len(custo)}  "
          f"liquido: {len(ganho) - len(custo)}")
    for q in sorted(disparos):
        marca = ("GANHO" if q in ganho else "CUSTO" if q in custo else "neutro")
        print(f"  {marca:7}{q:22}{str(disparos[q])[:34]:36}"
              f"{exemplos[q].query[:64]}")

    SAIDA.write_text(json.dumps({
        "n": len(exemplos), "disparos": len(disparos), "em_abs": len(em_abs),
        "ganho": len(ganho), "custo": len(custo),
        "liquido": len(ganho) - len(custo),
        "detalhe": {q: disparos[q] for q in sorted(disparos)},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
