#!/usr/bin/env python3
"""A LICENCA DE ABSTENCAO na rota de KU — a rota que nunca teve uma.

Abri as 8 erradas de KU e SEIS SAO DE ABSTENCAO. O pote e' exatamente a lacuna
contra a Mastra: 70 + 6 = 76.

As seis sao do tipo mais limpo que este benchmark produz — a pergunta nomeia uma
entidade ausente e uma PARECIDA esta presente: Shinjuku contra Harajuku, Dr.
Johnson contra Dr. Smith, table tennis contra tennis, football contra baseball.

O QUE JOGA CONTRA: quatro das seis sao "how many / how often / how long", a forma
de valor derivado que produziu recusa falsa em todas as medicoes anteriores. Por
isso a licenca aqui e' a V3, com a clausula de valor derivado — a mesma que
manteve 23 de 23 verdadeiros no conferente v2.

UMA VARIAVEL: a licenca. Memoria identica a celula B, que faz 70/78.

Previsao registrada e commitada ANTES em `previsao_licenca_ku.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_licenca_ku.py
"""
from __future__ import annotations

import importlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
import sistema_ku as KU  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from sonda_ku_acervo import CHARS_MAX, acervo_datado  # noqa: E402
from sonda_leitor_ku import SYSTEM_KU  # noqa: E402
from sonda_licenca_v3 import LICENCA_V3  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

TOKENS = 8192
# --combinado empilha a instrucao de recencia com a licenca. Declarado como
# braco de COMPOSICAO em previsao_ku_combinado.json, nao como uma variavel.
COMBINADO = "--combinado" in sys.argv
CONTROLE = 74 if COMBINADO else 70
ALVO_MASTRA = 76
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"
REC = re.compile(r"not mentioned|do not mention|does not mention|not enough|"
                 r"cannot determine|no record", re.I)


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_ku_s")}
    cru = {i["question_id"]: i for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    cli_ex = cliente_de(KU.MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    base = json.loads((HERE / "resultados_ku_acervo.json").read_text(
        encoding="utf-8"))["B"]["certo"]

    memorias, fora = {}, []
    for qid, exemplo in sorted(exemplos.items()):
        item = cru.get(qid, {})
        acervo = acervo_datado(exemplo, item)
        fatos = KU.memoria_ku(exemplo, item, cli_ex, mod, diretorio, "fatos")
        if acervo is None or fatos is None:
            fora.append(qid)
            continue
        memorias[qid] = (fatos + "\n---\n" + acervo[0])[:CHARS_MAX]
    qids = sorted(memorias)

    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   (SYSTEM_KU if COMBINADO else SYSTEM_PROJETO)
                                   + LICENCA_V3) or "").strip(),
            qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, "knowledge-update", q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in fora:
        certo[q] = False

    ab = [q for q in exemplos if q.endswith("_abs")]
    no = [q for q in exemplos if not q.endswith("_abs")]
    a_ab, d_ab = sum(bool(base[q]) for q in ab), sum(bool(certo[q]) for q in ab)
    a_no, d_no = sum(bool(base[q]) for q in no), sum(bool(certo[q]) for q in no)
    total = d_ab + d_no
    recusou = [q for q in qids if REC.search(respostas[q] or "")]
    verdade = [q for q in recusou if q.endswith("_abs")]

    print(f"knowledge-update: {len(exemplos)} perguntas, controle {CONTROLE}")
    print(f"  {'abstencao':<12}{a_ab:>4} -> {d_ab:<4} {d_ab-a_ab:+d}   de {len(ab)}")
    print(f"  {'as normais':<12}{a_no:>4} -> {d_no:<4} {d_no-a_no:+d}   de {len(no)}")
    print(f"  {'TOTAL':<12}{CONTROLE:>4} -> {total:<4} {total-CONTROLE:+d}")
    print(f"  recusou em {len(recusou)}, {len(verdade)} verdadeiras -> precisao "
          f"{len(verdade)/max(len(recusou),1):.0%}, recall {len(verdade)}/{len(ab)}")
    print(f"  previsao: {'75 (faixa 70-77)' if COMBINADO else 'total 71 (65-76)'}")
    print("  " + ("PAGA" if total > CONTROLE else "MORRE: o total nao subiu"))
    print(f"  alvo para superar a Mastra: {ALVO_MASTRA}"
          + ("   ALCANCADO" if total >= ALVO_MASTRA else ""))

    destino = HERE / ("resultados_ku_combinado.json" if COMBINADO
                      else "resultados_licenca_ku.json")
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "total": total, "n": len(exemplos),
         "abstencao": [a_ab, d_ab, len(ab)], "normais": [a_no, d_no, len(no)],
         "recusas": len(recusou), "recusas_verdadeiras": len(verdade),
         "certo": certo, "respostas": respostas}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
