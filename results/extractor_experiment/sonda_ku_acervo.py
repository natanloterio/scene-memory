#!/usr/bin/env python3
"""O ACERVO INTEIRO em KNOWLEDGE-UPDATE — a rota que ficou de fora.

O acervo pagou nas QUATRO rotas das 422 (+4, +2, +2, +2) e nunca perdeu. KU nao
entrou em nenhuma: le' 2000 palavras de fato datado e faz 64/78. E' a maior
lacuna que sobra contra a Mastra (faltam 12).

O CONTRA-ARGUMENTO, e por que ele nao fecha a porta: a medicao propria de KU diz
que texto cru PERDE de fato datado por 23 pontos ali (41 contra 64), a unica
categoria onde isso acontece. Mas aquilo era texto cru do TOP-K e SEM DATA. KU e'
escolher qual versao de um fato e' a atual, e para isso a data e' a evidencia —
aquele -23 testou datacao, nao volume.

DUAS CELULAS, uma variavel cada uma contra o controle de 64:
  A  acervo inteiro DATADO, renderizacao identica a da rota temporal
  B  fatos datados de hoje + "---" + o acervo de A — a forma do hibrido que
     rendeu +5 e cuja receita se perdeu, agora com acervo no lugar do top-k

Previsao registrada e commitada ANTES em `previsao_ku_acervo.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_ku_acervo.py
"""
from __future__ import annotations

import importlib
import json
import statistics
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

from scene_memory import datasets  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

CHARS_MAX = 700000
TOKENS = 8192
CONTROLE = 64
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"


def acervo_datado(exemplo, cru_item) -> tuple[str, bool] | None:
    """Todas as sessoes, cada uma com a sua data, na ordem original do palheiro.

    Ordem ORIGINAL e nao BM25: em KU o que decide e' qual versao do fato e' a
    mais nova, e a ordem do palheiro ja' e' a ordem do tempo. Isso e' um desvio
    em relacao as celulas das 422, e vai declarado aqui em vez de escondido.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    partes = [f"Today: {hoje}"]
    for u in exemplo.units:
        partes.append(f"[{datas[u.ts].split(' (')[0]}]\n{u.text}")
    texto = "\n\n".join(partes)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_ku_s")}
    cru = {i["question_id"]: i for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    cli_ex = cliente_de(KU.MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    memorias = {"A": {}, "B": {}}
    cortes = {"A": 0, "B": 0}
    fora = []
    for qid, exemplo in sorted(exemplos.items()):
        item = cru.get(qid, {})
        acervo = acervo_datado(exemplo, item)
        fatos = KU.memoria_ku(exemplo, item, cli_ex, mod, diretorio, "fatos")
        if acervo is None or fatos is None:
            fora.append(qid)
            continue
        memorias["A"][qid] = acervo[0]
        cortes["A"] += acervo[1]
        texto_b = fatos + "\n---\n" + acervo[0]
        memorias["B"][qid] = texto_b[:CHARS_MAX]
        cortes["B"] += len(texto_b) > CHARS_MAX

    print(f"knowledge-update: {len(exemplos)} perguntas, {len(fora)} fora, "
          f"controle (fatos datados) {CONTROLE}")

    cli = S.cliente(TOKENS, True)
    juiz = S.cliente(256, False)
    saida = {}
    for nome in ("A", "B"):
        qids = sorted(memorias[nome])
        with ThreadPoolExecutor(12) as pool:
            respostas = dict(zip(qids, pool.map(
                lambda q: (L.responder(memorias[nome][q], str(exemplos[q].query),
                                       cli, SYSTEM_PROJETO) or "").strip(), qids)))
        with ThreadPoolExecutor(12) as pool:
            certo = dict(zip(qids, pool.map(
                lambda q: S.corrigir_oficial(juiz, "knowledge-update", q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        for q in fora:
            certo[q] = False
        acerto = sum(certo.values())
        pal = statistics.mean(len(memorias[nome][q].split()) for q in qids)
        vazias = sum(1 for r in respostas.values() if not r)
        rotulo = "acervo datado" if nome == "A" else "fatos + acervo"
        print(f"  {nome} {rotulo:<16}{acerto:>4}/{len(exemplos)}"
              f"  {acerto/len(exemplos):>4.0%}   {acerto-CONTROLE:+d}"
              f"   {pal:>7.0f} palavras   cortadas {cortes[nome]}, vazias {vazias}")
        print("    " + ("PAGA" if acerto - CONTROLE >= 3 else "morre: nao bate por 3"))
        saida[nome] = {"acerto": acerto, "n": len(exemplos), "palavras": round(pal),
                       "cortadas": cortes[nome], "vazias": vazias,
                       "certo": certo, "respostas": respostas}

    destino = HERE / "resultados_ku_acervo.json"
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps({**anterior, "controle": CONTROLE, **saida},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
