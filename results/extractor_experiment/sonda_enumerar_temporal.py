#!/usr/bin/env python3
"""ENUMERAR EVENTOS DATADOS antes de responder — o analogo temporal do unico
mecanismo de prompt que pagou grande neste repositorio.

O enumerar-antes-de-contar pagou +6 nas 113 de contagem e e' o unico braco de
prompt vivo. As erradas restantes da rota temporal sao de ORDEM e RECENCIA
(ordem de museus, ordem de viagens, streaming mais recente, 'four weeks ago') —
a mesma forma de erro: responder de uma vez o que exigia listar primeiro.
Nunca foi tentado em temporal.

UMA variavel contra o sistema atual (licao 3 — o enumerar v1 morreu por mudar
duas coisas): a ultima frase do SYSTEM da rota temporal vira o procedimento de
enumerar eventos datados + linha ANSWER. Memoria canonica identica (acervo
datado inteiro), gate de ausencia mantido (4 disparos, sem leitor), think=True
8192, juiz oficial.

Previsao commitada ANTES em previsao_enumerar_temporal.json. Barra: morre se a
rota ficar <= 123/129.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_enumerar_temporal.py [--dry]
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from integrar_busca_ausencia import regra  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import extrair_resposta  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

# 8192 QUEBROU NA GUARDA do cliente vertex: 7862 tokens de pensamento e zero
# sobrando para o rascunho enumerado + ANSWER — a licao 6 (o orcamento de
# saida e' uma variavel), a mesma quebra do enumerar da contagem com 2048.
# 16384 e' conserto de instrumento, declarado como o D3 do teto_quatro:
# "braco menos sistema" nao e' puramente o procedimento, e' procedimento
# + orcamento. A guarda de MAX_TOKENS e sem_linha continua vigiando.
TOKENS = 16384
PALAVRAS_LONGA = 60
RESPOSTA_GATE = "not mentioned"

# So' o procedimento, sem licenca — a receita exata do enumerar v2.
SYSTEM_ENUMERAR_TEMPORAL = SYSTEM_PROJETO.replace(
    "Answer with ONLY the value, no explanation.",
    "When the question asks WHEN something happened, which came FIRST or LAST "
    "or most RECENTLY, in what ORDER things happened, or how much time passed "
    "BETWEEN events, do not answer at once. First write one line per relevant "
    "event with its date, taking the date from the dated session it appears "
    "in, and skip nothing that fits. Then read the answer off the dated lines "
    "you wrote. For every other question, answer directly.\n"
    "Finish with a single last line, exactly: ANSWER: <the value>")


def main() -> None:
    dry = "--dry" in sys.argv
    exemplos, notas, cru = carregar()
    base = json.loads((HERE / "resultados_e2e_canonica.json").read_text(
        encoding="utf-8"))
    alvos = sorted(q for q, r in base["rotas"].items() if r == "temporal")
    atual = json.loads((HERE / "resultados_ausencia_temporal.json").read_text(
        encoding="utf-8"))["certo"]

    gateadas = {q for q in alvos if regra(exemplos[q])}
    memorias, fora = {}, []
    for q in alvos:
        m = memoria_k(exemplos[q], cru[q], 0)
        if m is None:
            fora.append(q)
            continue
        memorias[q] = m[0]
    qids = sorted(memorias)
    pal = statistics.mean(len(memorias[q].split()) for q in qids)
    print(f"rota temporal: {len(alvos)} perguntas, {len(gateadas)} gateadas, "
          f"{len(fora)} sem memoria: {fora}; {pal:.0f} palavras medias")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = S.cliente(TOKENS, True)
        return local.c

    if dry:
        sonda = S.cliente(TOKENS, True)
        hits = sum(1 for q in qids if q not in gateadas and L._cache(
            L.CACHE_RESPOSTA, sonda, SYSTEM_ENUMERAR_TEMPORAL,
            L.user_leitor(memorias[q], str(exemplos[q].query))).exists())
        print(f"  DRY: {hits} em cache de {len(qids) - len(gateadas)} a ler")
        return

    trava = threading.Lock()
    finish = {}

    def responder(q: str) -> tuple[str, bool]:
        if q in gateadas:
            return RESPOSTA_GATE, True
        cli = _cli()
        user = L.user_leitor(memorias[q], str(exemplos[q].query))
        novo = not L._cache(L.CACHE_RESPOSTA, cli,
                            SYSTEM_ENUMERAR_TEMPORAL, user).exists()
        bruto = L._chamar(L.CACHE_RESPOSTA, cli, SYSTEM_ENUMERAR_TEMPORAL, user)
        if novo:
            with trava:
                finish[q] = getattr(cli, "last_finish_reason", None)
        return extrair_resposta(bruto)

    with ThreadPoolExecutor(12) as pool:
        pares = dict(zip(qids, pool.map(responder, qids)))
    respostas = {q: (p[0] or "").strip() for q, p in pares.items()}
    sem_linha = sum(1 for q, p in pares.items()
                    if q not in gateadas and not p[1])

    juiz = S.cliente(256, False)
    categoria = {q: (notas[q]["categoria"] if q in notas
                     else cru[q]["question_type"]) for q in qids}
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: CO.nota_oficial(L._chamar(
                L.CACHE_NOTA, juiz, "",
                CO.prompt_oficial(categoria[q], str(exemplos[q].query),
                                  str(exemplos[q].gold_answer), respostas[q],
                                  abstention=q.endswith("_abs")))), qids)))
    for q in fora:
        certo[q] = False

    n_vazias = sum(1 for q in qids if not respostas[q])
    n_longas = sum(1 for q in qids
                   if len(respostas[q].split()) > PALAVRAS_LONGA)
    ruins = {r for r in finish.values() if r and "MAX_TOKENS" in str(r)}
    t = sum(bool(certo[q]) for q in alvos)
    antes = sum(bool(atual[q]) for q in alvos)
    ganhou = sorted(q for q in alvos if certo.get(q) and not atual[q])
    perdeu = sorted(q for q in alvos if atual[q] and not certo.get(q))

    print(f"\n  guarda: vazias {n_vazias}, longas {n_longas}, sem linha ANSWER "
          f"{sem_linha}, finish das {len(finish)} novas: "
          f"{sorted({str(r) for r in finish.values()})}")
    if ruins:
        print("  ATENCAO: MAX_TOKENS — invalido ate' se explicar")
    print(f"\n  rota temporal: {antes}/129 -> {t}/129 ({t - antes:+d})   "
          f"barra: morre se <= 123")
    print(f"  viradas: ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    for q in ganhou:
        print(f"    +{q}")
    for q in perdeu:
        print(f"    -{q}")

    (HERE / "resultados_enumerar_temporal.json").write_text(json.dumps({
        "n": len(alvos), "antes": antes, "depois": t,
        "sem_linha_answer": sem_linha, "sem_memoria": fora,
        "guardas": {"vazias": n_vazias, "longas": n_longas,
                    "finish_reason_novas": {q: str(r) for q, r in finish.items()}},
        "ganhou": ganhou, "perdeu": perdeu,
        "certo": {q: bool(certo.get(q, False)) for q in alvos},
        "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_enumerar_temporal.json")


if __name__ == "__main__":
    main()
