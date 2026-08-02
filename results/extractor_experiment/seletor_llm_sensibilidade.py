#!/usr/bin/env python3
"""SENSIBILIDADE do seletor a UM defeito de parser. NAO e' a leitura declarada.

Existe para medir o tamanho de um vies cuja DIRECAO e' conhecida, sem trocar o
numero publicado por ele.

O que aconteceu: 7 das 5601 respostas vem no formato "100 — this session
clearly contains an instance..." — o score seguido do texto da propria regua.
Sao scores validos. Os dois criterios declarados os jogam para -1, ou seja,
ABAIXO de toda sessao que tirou zero, que e' a pior posicao possivel. Cinco das
sete sao sessoes de OURO, quatro delas com score 100.

O vies portanto tem direcao unica: os dois criterios declarados SUBESTIMAM a
cobertura, nunca a superestimam. Este script diz por quanto.

E' UMA SENSIBILIDADE, e o numero publicado continua sendo o das duas leituras
declaradas. Este terceiro parser foi escrito DEPOIS de ver quais perguntas ele
viraria, e uma regra de leitura escolhida depois do resultado nao e' medicao.

Uso: /home/loterio/anaconda3/bin/python3 .../seletor_llm_sensibilidade.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import seletor_llm as S  # noqa: E402
from alvos_acervo import carregar_tudo, descobertas  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

PROSA = re.compile(r"^\s*(\d+)\s*[—–-]")
KS = (5, 10, 20, 30)


def main() -> None:
    exemplos, bruto = carregar_tudo()
    fora, dentro = descobertas(exemplos, bruto)
    alvos = sorted(fora + dentro)
    cli = cliente_de(S.MODELO, S.TOKENS, False)
    retriever = make_retriever("bm25")

    ranks, palavras = {}, {}
    for qid in alvos:
        build_user = S.build_user_de(str(exemplos[qid].query))
        exemplo = exemplos[qid]
        scores = {}
        for unidade in exemplo.units:
            texto = json.loads(caminho(S.CACHE, qid, unidade, cli, S.SYSTEM,
                                       build_user, S.UNIT_CHARS)
                               .read_text(encoding="utf-8")).get("texto") or ""
            achado = (S.LINHA.search(texto) or S.NUMERO_SO.match(texto)
                      or PROSA.match(texto))
            scores[unidade.id] = (max(0, min(100, int(achado.group(1))))
                                  if achado else -1)
        rank_bm25 = {r.unit_id: i for i, r in enumerate(
            retriever.retrieve(exemplo.units, exemplo.query, len(exemplo.units)))}
        ordem = sorted(exemplo.units,
                       key=lambda u: (-scores[u.id],
                                      rank_bm25.get(u.id, len(exemplo.units))))
        ouro = set(bruto[qid].get("answer_session_ids", []))
        ranks[qid] = (sorted(i + 1 for i, u in enumerate(ordem)
                             if u.session_id in ouro), len(ouro))
        palavras[qid] = {k: len(" ".join(u.text for u in ordem[:k]).split())
                         for k in (10, 20)}

    def cobertura(qids, k: int) -> float:
        return statistics.mean(
            float(bool(r) and len(r) == n and max(r) <= k)
            for r, n in (ranks[q] for q in qids))

    print("SENSIBILIDADE — terceiro parser, NAO declarado antes. Nao publique "
          "isto como a medida.")
    saida = {}
    for nome, qids in (("113", alvos), ("as_24", fora), ("as_89", dentro)):
        saida[nome] = {str(k): cobertura(qids, k) for k in KS}
        print(f"  {nome:<7}" + "".join(
            f"  k={k}: {cobertura(qids, k):>6.1%}"
            f" ({sum(bool(r) and len(r) == n and max(r) <= k for r, n in (ranks[q] for q in qids))}"
            f"/{len(qids)})" for k in KS))
    for k in (10, 20):
        saida[f"palavras_top{k}"] = statistics.mean(
            palavras[q][k] for q in alvos)
    destino = HERE / "resultados_seletor_llm_sensibilidade.json"
    destino.write_text(json.dumps(
        {"aviso": "terceiro parser escrito DEPOIS de ver o resultado. E' uma "
                  "sensibilidade a um vies de direcao conhecida, nao a medida "
                  "declarada. A medida esta em resultados_seletor_llm_113.json.",
         "cobertura": saida}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
