#!/usr/bin/env python3
"""Um LEITOR PROPRIO para knowledge-update — a rota que nunca teve um.

KU esta em 70/78 e precisa de 76 para superar a Mastra. E' a menor lacuna com
mecanismo identificado, e a rota dela roda o SYSTEM generico do projeto — o
mesmo do tronco e da temporal. Todas as outras rotas ganharam prompt proprio em
algum momento: enumerar v2 na contagem (+6), recomendacao v2 na de preferencia
(+5). A categoria para a qual este projeto foi construido, nao.

POR QUE A LEI DA CASA PREVE QUE PAGUE: seis medicoes dizem que instrucao GLOBAL
custa mais do que compra; tres dizem que instrucao COM GATILHO paga. A rota de
KU e' gateada — por rotulo, o que e' ressalva grave para o numero, mas para este
braco significa que a instrucao nao pode cobrar em nenhuma outra pergunta do
benchmark, por construcao.

UMA VARIAVEL: o prompt. Memoria identica a celula B (fatos datados + acervo
datado, 70/78), mesmo orcamento, mesmo raciocinio, mesmo corretor.

Previsao registrada e commitada ANTES em `previsao_leitor_ku.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_leitor_ku.py
"""
from __future__ import annotations

import importlib
import json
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

from scene_memory import datasets  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

TOKENS = 8192
CONTROLE = 70
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"

# A operacao da categoria, dita ao leitor. A memoria ja' entrega as datas — foi
# isso que rendeu +6 nela. O que faltava era o PEDIDO.
SYSTEM_KU = SYSTEM_PROJETO.replace(
    "Answer with ONLY the value, no explanation.",
    "The facts may contain SEVERAL VERSIONS of the same thing, written on "
    "different dates: an older value and a newer one that replaced it. Each "
    "block is tagged with its date. Answer with the value from the MOST RECENT "
    "date — not the first one you find, not the one mentioned most often, and "
    "never a combination of the two. If the newest block contradicts an older "
    "one, the newest wins. Answer with ONLY the value, no explanation.")


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_ku_s")}
    cru = {i["question_id"]: i for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    cli_ex = cliente_de(KU.MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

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
    print(f"knowledge-update: {len(exemplos)} perguntas, {len(fora)} fora, "
          f"controle (leitor generico) {CONTROLE}")

    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_KU) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, "knowledge-update", q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in fora:
        certo[q] = False

    acerto = sum(certo.values())
    vazias = sum(1 for r in respostas.values() if not r)
    print(f"\n  leitor de KU   {acerto:>4}/{len(exemplos)}"
          f"  {acerto/len(exemplos):>4.0%}   {acerto-CONTROLE:+d}"
          f"   vazias {vazias}")
    print(f"  previsao 73, faixa 66-78")
    print("  " + ("PAGA" if acerto - CONTROLE >= 3 else "MORRE: nao rende 3"))
    print(f"  alvo para superar a Mastra: 76")

    base = json.loads((HERE / "resultados_ku_acervo.json").read_text(
        encoding="utf-8"))["B"]["certo"]
    viram = [q for q in qids if certo[q] and not base.get(q)]
    caem = [q for q in qids if not certo[q] and base.get(q)]
    print(f"  viraram para certo: {len(viram)}   quebraram: {len(caem)}")

    destino = HERE / "resultados_leitor_ku.json"
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "acerto": acerto, "n": len(exemplos),
         "vazias": vazias, "viraram": viram, "quebraram": caem,
         "certo": certo, "respostas": respostas}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
