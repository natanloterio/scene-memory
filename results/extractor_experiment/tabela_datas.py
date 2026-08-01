#!/usr/bin/env python3
"""A tabela final da linha de datas, com e sem as perguntas contaminadas.

Cinco memorias, o mesmo leitor, o mesmo corretor, o mesmo k=10 e o mesmo
orcamento de 2000 palavras de texto de fato:

  controle        extrator antigo, sem data nenhuma            (d30d723)
  sorteio2        extrator antigo, SEGUNDO sorteio             piso de ruido
  sessao          controle + data da sessao na renderizacao    (105373a)
  datado          extrator com a data no pedido, [when: ...]   sem data no render
  datado+sessao   os dois sinais juntos

EXCLUSAO. 13 das 266 perguntas tem ao menos uma unidade truncada no top-10 —
5 no cache antigo, que sustenta todo numero publicado deste projeto, e 8 no
datado. A taxa e' a mesma nos dois (0,28% e 0,30% das unidades), entao a
instrucao da data nao cortou mais. Elas saem de TODOS os bracos ao mesmo tempo,
e a tabela e' impressa nas duas versoes: quem quiser conferir que a exclusao nao
inventou o resultado compara as duas.

O PISO DE RUIDO E' A REGUA. |sorteio2 - controle| e' o quanto o extrator anda
sozinho, sem nenhuma mudanca. Efeito menor que isso nao afirma nada.

Uso: /home/loterio/anaconda3/bin/python3 .../tabela_datas.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

CATEGORIAS = ("temporal-reasoning", "multi-session")
EXCLUIR = set(json.loads((HERE / "excluir_truncadas.json").read_text(encoding="utf-8")))


def _por_pergunta(caminho: Path, chave: str | None = None):
    if not caminho.exists():
        return None
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if chave:
        dados = dados[chave]
    return {q: bool(v) for q, v in dados["por_pergunta"].items()}


def bracos(categoria: str) -> dict[str, dict[str, bool] | None]:
    return {
        "controle": _por_pergunta(HERE / "resultados_varredura_k.json",
                                  f"{categoria}|k=10|2000"),
        "sorteio2": _por_pergunta(HERE / f"resultados_sorteio2_{categoria}.json"),
        "sessao": _por_pergunta(HERE / f"resultados_sonda_datas_{categoria}.json"),
        "datado": _por_pergunta(HERE / f"resultados_datado_{categoria}.json"),
        "datado+sessao": _por_pergunta(
            HERE / f"resultados_datado_sessao_{categoria}.json"),
    }


def main() -> None:
    for categoria in CATEGORIAS:
        arms = bracos(categoria)
        presentes = {n: v for n, v in arms.items() if v}
        if len(presentes) < 2:
            continue
        ids = set.intersection(*[set(v) for v in presentes.values()])
        print(f"\n{'=' * 78}\n{categoria}\n")
        for rotulo, conjunto in (("TODAS", sorted(ids)),
                                 ("sem as truncadas", sorted(ids - EXCLUIR))):
            base = presentes.get("controle")
            piso = presentes.get("sorteio2")
            print(f"  {rotulo} ({len(conjunto)} perguntas)")
            for nome, v in presentes.items():
                acerto = sum(v[q] for q in conjunto)
                delta = acerto - sum(base[q] for q in conjunto) if base else 0
                print(f"    {nome:<16} {acerto:>3}/{len(conjunto)} = "
                      f"{acerto/len(conjunto):>4.0%}   vs controle {delta:+d}")
            if piso and base:
                ruido = abs(sum(piso[q] for q in conjunto)
                            - sum(base[q] for q in conjunto))
                print(f"    {'-' * 60}")
                print(f"    PISO DE RUIDO do extrator (|sorteio2 - controle|): "
                      f"{ruido} perguntas = {ruido/len(conjunto):.1%}")
                for nome in ("sessao", "datado", "datado+sessao"):
                    if nome not in presentes:
                        continue
                    d = (sum(presentes[nome][q] for q in conjunto)
                         - sum(base[q] for q in conjunto))
                    veredito = ("AFIRMA" if abs(d) > ruido
                                else "dentro do ruido, NAO afirma nada")
                    print(f"      {nome:<16} {d:+3d}  ->  {veredito}")
            print()


if __name__ == "__main__":
    main()
