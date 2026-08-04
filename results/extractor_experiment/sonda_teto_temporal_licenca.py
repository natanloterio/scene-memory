#!/usr/bin/env python3
"""O TETO de temporal COM LICENCA — a medicao que decide se a meta e' possivel.

A meta (superar a Mastra em todos os indicadores) precisa de temporal 128/133.
O teto oficial medido (teto_oficial.py, 08-02) e' 124 — SEM licenca, com 5 _abs
entre os 9 fora-de-alcance: o oraculo forca resposta na armadilha e o template
oficial de abstencao recusa. Se com licenca o teto passar de 128, a meta e'
alcancavel em construcao e o que falta e' sistema; se nao passar, o alvo esta
acima do teto mesmo com evidencia perfeita E abstencao perfeita, e a meta
completa nao fecha por este caminho.

DESENHO — o mesmo do teto_quatro/teto_multi_licenca, aplicado a temporal:
  memoria   texto CRU das sessoes de ouro, DATADO (D2: [AAAA/MM/DD] por sessao
            e 'Today:' na frente) — importado de sonda_teto_quatro.memoria_de
  leitor    SYSTEM_PROJETO + LICENCA_V3 (a que resolveu 13/13 abstencoes no
            acervo, 748ef22), think=True, 8192
  juiz      OFICIAL (a regua da meta), template de abstencao nas _abs;
            substring_match_relaxed lado a lado
  guardas   vazias e sem-nota 0; longas > 60 palavras <= 15%; finish_reason
            das chamadas novas vigiado — MAX_TOKENS invalida ate' se explicar

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_teto_temporal_licenca.py [--dry]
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
from olhar_multissessao import carregar  # noqa: E402
from sonda_teto_quatro import memoria_de  # noqa: E402
from sonda_licenca_v3 import LICENCA_V3  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

CATEGORIA = "temporal-reasoning"
TOKENS = 8192
CHARS_MAX = 120000
PALAVRAS_LONGA = 60
FRACAO_LONGA_MAX = 0.15
SISTEMA_LEITOR = SYSTEM_PROJETO + LICENCA_V3
TETO_SEM_LICENCA = 124        # teto_oficial.py, 08-02
ALVO = 128                    # superar a Mastra (127 + 1)


def main() -> None:
    dry = "--dry" in sys.argv
    exemplos, notas, cru = carregar()
    alvos = sorted(q for q, n in notas.items() if n["categoria"] == CATEGORIA)

    memorias, cortados, vazias = {}, 0, []
    for qid in alvos:
        texto = memoria_de(exemplos[qid], cru[qid], com_data=True)
        if len(texto) > CHARS_MAX:
            cortados += 1
            texto = texto[:CHARS_MAX]
        if not texto.strip():
            vazias.append(qid)
        memorias[qid] = texto

    n = len(alvos)
    pal = statistics.mean(len(memorias[q].split()) for q in alvos)
    print(f"{CATEGORIA}: {n} perguntas, {pal:.0f} palavras de evidencia media"
          + (f", {cortados} cortadas" if cortados else "")
          + (f", {len(vazias)} memorias vazias: {vazias}" if vazias else ""))

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = S.cliente(TOKENS, True)
        return local.c

    if dry:
        sonda = S.cliente(TOKENS, True)
        hits = sum(1 for q in alvos if L._cache(
            L.CACHE_RESPOSTA, sonda, SISTEMA_LEITOR,
            L.user_leitor(memorias[q], str(exemplos[q].query))).exists())
        print(f"  DRY: {hits}/{n} respostas do leitor em cache, "
              f"{n - hits} chamadas novas; zero chamada feita")
        return

    trava = threading.Lock()
    finish = {}

    def responder(qid: str) -> str:
        cli = _cli()
        user = L.user_leitor(memorias[qid], str(exemplos[qid].query))
        novo = not L._cache(L.CACHE_RESPOSTA, cli, SISTEMA_LEITOR, user).exists()
        texto = (L._chamar(L.CACHE_RESPOSTA, cli, SISTEMA_LEITOR, user) or "").strip()
        if novo:
            with trava:
                finish[qid] = getattr(cli, "last_finish_reason", None)
        return texto

    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(alvos, pool.map(responder, alvos)))

    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(alvos, pool.map(
            lambda q: CO.nota_oficial(L._chamar(
                L.CACHE_NOTA, juiz, "",
                CO.prompt_oficial(CATEGORIA, str(exemplos[q].query),
                                  str(exemplos[q].gold_answer), respostas[q],
                                  abstention=q.endswith("_abs")))), alvos)))

    casador = {q: bool(match(respostas[q], str(exemplos[q].gold_answer)))
               for q in alvos}
    n_vazias = sum(1 for q in alvos if not respostas[q])
    n_longas = sum(1 for q in alvos
                   if len(respostas[q].split()) > PALAVRAS_LONGA)
    ruins = {r for r in finish.values() if r and "MAX_TOKENS" in str(r)}
    t = sum(certo.values())
    m = sum(casador.values())
    abs_qs = [q for q in alvos if q.endswith("_abs")]
    t_abs = sum(certo[q] for q in abs_qs)

    print(f"\n  guarda: vazias {n_vazias}, longas {n_longas} = {n_longas/n:.0%}, "
          f"finish das {len(finish)} novas: {sorted({str(r) for r in finish.values()})}")
    if n_longas / n > FRACAO_LONGA_MAX:
        print("  ATENCAO: longas acima de 15% — braco NAO vale como teto")
    if ruins:
        print("  ATENCAO: MAX_TOKENS em chamada nova — invalido ate' se explicar")

    print(f"\n  teto SEM licenca (08-02)     {TETO_SEM_LICENCA}/133")
    print(f"  TETO COM LICENCA (oficial)   {t}/133 = {t/n:.0%}   "
          f"matcher {m/n:.0%}   _abs {t_abs}/{len(abs_qs)}")
    print(f"  alvo da meta                 {ALVO}/133   -> "
          + ("ALCANCAVEL em construcao" if t >= ALVO
             else f"INALCANCAVEL por evidencia+abstencao (faltam {ALVO - t} no teto)"))

    (HERE / "resultados_teto_temporal_licenca.json").write_text(json.dumps({
        "n": n, "teto_oficial_com_licenca": t, "teto_sem_licenca": TETO_SEM_LICENCA,
        "alvo": ALVO, "alcancavel": t >= ALVO, "matcher": m,
        "abs": [t_abs, len(abs_qs)], "palavras_memoria": round(pal),
        "guardas": {"vazias": n_vazias, "longas": n_longas,
                    "finish_reason_novas": {q: str(r) for q, r in finish.items()}},
        "certo": {q: bool(v) for q, v in certo.items()},
        "matcher_por_pergunta": casador, "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_teto_temporal_licenca.json")


if __name__ == "__main__":
    main()
