#!/usr/bin/env python3
"""As 40 viradas, uma a uma, com o motivo que o corretor novo escreveu.

Nao mede nada e nao chama nada: le' o cache que a re-correcao ja' pagou. Existe
porque o numero de cabecalho — 130 viradas para VERDADEIRO contra 1 para FALSO —
nao diz se a nota nova esta CERTA. Uma regua que so' aceita produz exatamente o
mesmo grafico subindo, seja consertando um furo, seja afrouxando. A unica forma
de separar os dois e' ler as viradas, e para isso elas precisam estar em disco.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/auditar_viradas.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from coletar_bracos import bracos  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cliente = L.cliente_leitor()
    resultado = json.loads(
        (HERE / "resultados_corretor_pergunta.json").read_text(encoding="utf-8"))

    vistos: set = set()
    saida: list[dict] = []
    # Braco publicado DEPOIS do instantaneo da re-correcao nao esta na tabela e
    # nao pode ser auditado aqui. Isso acontece de verdade: `teto_quatro` foi
    # escrito por outra sessao durante esta rodada. Pular em silencio seria
    # esconder que a tabela e' um instantaneo; estourar seria pior.
    fora = [b["braco"] for b in bracos() if b["braco"] not in resultado["por_braco"]]
    if fora:
        print(f"AVISO: {len(fora)} bracos publicados depois do instantaneo, "
              f"fora desta auditoria: {', '.join(fora)}")
    for braco in bracos():
        if braco["braco"] not in resultado["por_braco"]:
            continue
        for virada in resultado["por_braco"][braco["braco"]]["viradas"]:
            qid = virada["id"]
            resposta = braco["respostas"][qid]
            if (qid, resposta) in vistos:
                continue
            vistos.add((qid, resposta))
            arquivo = L._cache(L.CACHE_NOTA, cliente, L.SYSTEM_CORRETOR,
                               L.user_corretor(str(exemplos[qid].query),
                                               str(exemplos[qid].gold_answer),
                                               resposta))
            bruto = json.loads(arquivo.read_text(encoding="utf-8"))["texto"]
            inicio, fim = bruto.find("{"), bruto.rfind("}")
            try:
                motivo = json.loads(bruto[inicio:fim + 1]).get("porque")
            except (ValueError, json.JSONDecodeError):
                motivo = None
            saida.append({
                "id": qid,
                "categoria": virada["categoria"],
                "pergunta": str(exemplos[qid].query),
                "gabarito": str(exemplos[qid].gold_answer),
                "resposta": resposta,
                "antes": virada["antes"],
                "depois": virada["depois"],
                "matcher": bool(match(resposta, str(exemplos[qid].gold_answer))),
                "porque_do_corretor_novo": motivo,
                "primeiro_braco": braco["braco"],
            })

    saida.sort(key=lambda v: (v["categoria"], v["id"]))
    destino = HERE / "viradas_corretor_pergunta.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"{len(saida)} viradas unicas (pergunta, resposta)")
    print(collections.Counter(v["categoria"] for v in saida))
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
