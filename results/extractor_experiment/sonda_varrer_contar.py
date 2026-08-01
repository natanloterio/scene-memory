#!/usr/bin/env python3
"""Varrer e depois contar — a mudanca de primitiva, testada com o cache de hoje.

DE ONDE VEM. As 27 subcontagens que sobraram no melhor braco se decompoem em
11 "a busca nao trouxe a sessao", 3 "o corte de orcamento removeu a linha" e
13 "estava tudo na memoria e nao foi contado". Ranking por semelhanca e' a
primitiva errada para "quantos X": ele devolve os k mais parecidos, nao TODOS os
que se qualificam. E tipo nao existe: a consulta medica extraida como
"user noticed: numbness in my left hand [time: March 15th]" nao e' contavel por
nenhum ranqueador.

O DESENHO, em duas passadas:

  1. VARRER  candidatos de k=20 SEM corte de orcamento (~5300 palavras). O
             leitor lista as linhas que sao INSTANCIAS do que a pergunta conta,
             verbatim, incluindo as que dizem a coisa com outras palavras.
  2. CONTAR  so' a lista da passada 1 vai para a segunda chamada, que soma ou
             conta e devolve o valor.

Custa DUAS chamadas por pergunta em vez de uma, e isso e' reportado.

SO' EM PERGUNTA DE CONTAGEM. O gatilho e' de codigo, nao do modelo: a v1 do
enumerar mostrou que instrucao nova solta no prompt vaza para categorias que
nao pediram nada (-15 em 156). Aqui as outras perguntas nem entram no braco.

Zero chamada de extracao: le o cache de k=20 que `extrair_topk.py` encheu.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_varrer_contar.py
"""
from __future__ import annotations

import importlib
import json
import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import AGREGACAO, cliente, extrair_resposta  # noqa: E402
from varredura_k import linhas_de  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K_VARRER, TOKENS, TOKENS_VARRER = 20, 1024, 4096

SYSTEM_VARRER = (
    "You are given facts about the user, in time order, and a question that "
    "asks HOW MANY or HOW MUCH of something.\n"
    "\n"
    "Your only job is to SELECT. Copy out every fact line that is an instance "
    "of the thing being counted. Rules:\n"
    "- Copy each selected line VERBATIM, one per output line. Do not rewrite.\n"
    "- A line counts as an instance even when it words the thing differently. "
    "A question about doctor's appointments is answered by a line about seeing "
    "a specialist, having a check-up, or a follow-up visit.\n"
    "- Two lines describing the SAME event are both copied. Deduplication is "
    "not your job.\n"
    "- Do not count. Do not total. Do not answer the question.\n"
    "- If no line qualifies, output the single word NONE. Never reply with "
    "an empty message."
)

SYSTEM_CONTAR = (
    "You are given the fact lines that qualify for a counting question, already "
    "selected. Count or add them up and answer.\n"
    "\n"
    "- Two lines describing the SAME event are ONE item. Merge them.\n"
    "- Respect any filter the question states — a period, a place, a person. "
    "Drop a line that does not satisfy it.\n"
    "- Show your working: one line per item you keep, then the total.\n"
    "Finish with a single last line, exactly: ANSWER: <the value>\n"
    "The value alone, no explanation."
)


def main() -> None:
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    candidatos, fora = {}, 0
    for qid in alvos:
        linhas = linhas_de(exemplos[qid], K_VARRER, cli_ex, mod, diretorio)
        if linhas is None:
            fora += 1
            continue
        candidatos[qid] = "\n".join(linhas)
    qids = sorted(candidatos)
    print(f"{CATEGORIA}: {len(qids)} perguntas de contagem, varredura em "
          f"k={K_VARRER} sem corte")
    if fora:
        print(f"  {fora} sem cache completo em k={K_VARRER}, fora da conta")
    print(f"  palavras por candidato: "
          f"{statistics.mean(len(candidatos[q].split()) for q in qids):.0f}\n")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    def _cli_varrer():
        # orcamento maior SO' na varredura: ela copia linhas, a contagem devolve
        # um valor. Um limite apertado aqui cortaria a selecao em silencio, que
        # e' o modo de falha que esta bancada ja pagou quatro vezes.
        if not hasattr(local, "cv"):
            local.cv = cliente(TOKENS_VARRER)
        return local.cv

    def _varrer(qid):
        return L._chamar(L.CACHE_RESPOSTA, _cli_varrer(), SYSTEM_VARRER,
                         f"Facts:\n{candidatos[qid]}\n\n"
                         f"Question: {exemplos[qid].query}\nSelected lines:")

    with ThreadPoolExecutor(16) as pool:
        selecionadas = dict(zip(qids, pool.map(_varrer, qids)))

    selecionadas = {q: ("" if v.strip().upper() == "NONE" else v)
                    for q, v in selecionadas.items()}
    vazias = sum(1 for q in qids if not selecionadas[q].strip())
    print(f"  passada 1: {vazias} perguntas com selecao VAZIA")
    print(f"  linhas selecionadas por pergunta: "
          f"{statistics.mean(len(selecionadas[q].strip().split(chr(10))) for q in qids if selecionadas[q].strip()):.1f}")

    def _contar(qid):
        return L._chamar(L.CACHE_RESPOSTA, _cli(), SYSTEM_CONTAR,
                         f"Selected facts:\n{selecionadas[qid].strip() or '(none)'}\n\n"
                         f"Question: {exemplos[qid].query}\nAnswer:")

    with ThreadPoolExecutor(16) as pool:
        brutas = dict(zip(qids, pool.map(_contar, qids)))
    respostas = {q: extrair_resposta(brutas[q])[0] for q in qids}
    sem_linha = sum(1 for q in qids if not extrair_resposta(brutas[q])[1])
    if sem_linha:
        print(f"  AVISO: {sem_linha} respostas sem a linha ANSWER")

    with ThreadPoolExecutor(16) as pool:
        avaliadas = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), respostas[q], _cli()),
            qids))
    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}

    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{CATEGORIA}|k=10|2000"]["por_pergunta"]
    v2 = json.loads((HERE / "resultados_enumerar_v2.json").read_text(
        encoding="utf-8"))["enumerar"]["certo"]

    c = sum(controle[q] for q in qids)
    e = sum(v2[q] for q in qids if q in v2)
    v = sum(certo[q] for q in qids)
    print(f"\n  controle k=10/2000       {c:>3}/{len(qids)} = {c/len(qids):>4.0%}")
    print(f"  enumerar v2 (uma passada) {e:>3}/{len(qids)} = {e/len(qids):>4.0%}")
    print(f"  VARRER e CONTAR           {v:>3}/{len(qids)} = {v/len(qids):>4.0%}"
          f"   vs controle {v - c:+d}   vs v2 {v - e:+d}")

    NUM = re.compile(r"-?\d[\d,]*\.?\d*")

    def numero(t):
        m = NUM.search(str(t).replace("$", ""))
        try:
            return float(m.group().replace(",", "").rstrip(".")) if m else None
        except ValueError:
            return None

    ab = ac = 0
    for q in qids:
        if certo[q]:
            continue
        a, g = numero(respostas[q]), numero(str(exemplos[q].gold_answer))
        if a is None or g is None:
            continue
        ab += a < g
        ac += a > g
    print(f"\n  erros: {ab} abaixo do gabarito, {ac} acima "
          f"(no controle era 76% abaixo)")

    destino = HERE / "resultados_varrer_contar.json"
    destino.write_text(json.dumps(
        {"n": len(qids), "por_pergunta": certo, "respostas": respostas,
         "selecionadas": selecionadas,
         "matcher": sum(match(respostas[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
