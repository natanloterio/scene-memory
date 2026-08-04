#!/usr/bin/env python3
"""A rota temporal com acervo datado SO-USUARIO — o ataque ao gap de leitura.

O sistema le 79k palavras na rota temporal e o teto com evidencia ouro (5k) e'
124-125: o gap e' degradacao por comprimento, nao cobertura. ~85% das palavras
do acervo sao turnos do ASSISTENTE (busca_ausencia.acervo_texto), e as
perguntas temporais sao sobre eventos do USUARIO. UMA variavel contra o
sistema atual: o texto de cada sessao vira so os turnos do usuario
(_TURNO_USUARIO, importado), com as MESMAS datas no render e o MESMO gate de
ausencia (os 4 disparos ficam, sem leitor).

Previsao commitada ANTES em previsao_acervo_usuario_temporal.json (e na
secao 5 de 833494f). Barra: morre se a rota ficar <= 123/129.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_acervo_usuario_temporal.py [--dry]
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
from busca_ausencia import _TURNO_USUARIO  # noqa: E402
from integrar_busca_ausencia import regra  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

TOKENS = 8192
CHARS_MAX = 700000
PALAVRAS_LONGA = 60
RESPOSTA_GATE = "not mentioned"


def so_usuario(texto: str) -> str:
    achou = _TURNO_USUARIO.findall(texto)
    return "\n".join(t.strip() for t in achou) if achou else ""


def memoria_usuario(exemplo, cru_item) -> tuple[str, bool, int] | None:
    """(texto, cortou, sessoes_sem_turno) — o render de memoria_k(k=0) com o
    texto de cada sessao trocado pelos turnos do usuario."""
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    sem_turno = 0
    blocos = [f"Today: {str(cru_item.get('question_date', '')).split(' (')[0]}"]
    for u in exemplo.units:
        turnos = so_usuario(u.text)
        if not turnos:
            sem_turno += 1
            continue
        blocos.append(f"[{datas[u.ts].split(' (')[0]}]\n{turnos}")
    texto = "\n\n".join(blocos)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX, sem_turno


def main() -> None:
    dry = "--dry" in sys.argv
    exemplos, notas, cru = carregar()
    base = json.loads((HERE / "resultados_e2e_canonica.json").read_text(
        encoding="utf-8"))
    alvos = sorted(q for q, r in base["rotas"].items() if r == "temporal")
    atual = json.loads((HERE / "resultados_ausencia_temporal.json").read_text(
        encoding="utf-8"))["certo"]

    gateadas = {q for q in alvos if regra(exemplos[q])}
    memorias, fora, cortadas, sem_turno_tot = {}, [], 0, 0
    for q in alvos:
        m = memoria_usuario(exemplos[q], cru[q])
        if m is None or not m[0].strip():
            fora.append(q)
            continue
        memorias[q] = m[0]
        cortadas += m[1]
        sem_turno_tot += m[2]
    qids = sorted(memorias)
    pal = statistics.mean(len(memorias[q].split()) for q in qids)
    print(f"rota temporal: {len(alvos)} perguntas, {len(gateadas)} gateadas, "
          f"{len(fora)} sem memoria (contam como erro): {fora}")
    print(f"  palavras medias so-usuario: {pal:.0f} (acervo inteiro: ~79000); "
          f"sessoes sem turno de usuario no total: {sem_turno_tot}; "
          f"cortadas {cortadas}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = S.cliente(TOKENS, True)
        return local.c

    if dry:
        sonda = S.cliente(TOKENS, True)
        hits = sum(1 for q in qids if q not in gateadas and L._cache(
            L.CACHE_RESPOSTA, sonda, SYSTEM_PROJETO,
            L.user_leitor(memorias[q], str(exemplos[q].query))).exists())
        print(f"  DRY: {hits} em cache de {len(qids) - len(gateadas)} "
              f"a ler; zero chamada feita")
        return

    trava = threading.Lock()
    finish = {}

    def responder(q: str) -> str:
        if q in gateadas:
            return RESPOSTA_GATE
        cli = _cli()
        user = L.user_leitor(memorias[q], str(exemplos[q].query))
        novo = not L._cache(L.CACHE_RESPOSTA, cli, SYSTEM_PROJETO, user).exists()
        texto = (L._chamar(L.CACHE_RESPOSTA, cli, SYSTEM_PROJETO, user) or "").strip()
        if novo:
            with trava:
                finish[q] = getattr(cli, "last_finish_reason", None)
        return texto

    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(responder, qids)))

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

    print(f"\n  guarda: vazias {n_vazias}, longas {n_longas}, finish das "
          f"{len(finish)} novas: {sorted({str(r) for r in finish.values()})}")
    if ruins:
        print("  ATENCAO: MAX_TOKENS — invalido ate' se explicar")
    print(f"\n  rota temporal: {antes}/129 (sistema atual) -> {t}/129 "
          f"({t - antes:+d})   barra: morre se <= 123")
    print(f"  viradas: ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    for q in ganhou:
        print(f"    +{q}")
    for q in perdeu:
        print(f"    -{q}")

    (HERE / "resultados_acervo_usuario_temporal.json").write_text(json.dumps({
        "n": len(alvos), "antes": antes, "depois": t,
        "palavras_media": round(pal), "sem_memoria": fora,
        "sessoes_sem_turno": sem_turno_tot, "cortadas": cortadas,
        "guardas": {"vazias": n_vazias, "longas": n_longas,
                    "finish_reason_novas": {q: str(r) for q, r in finish.items()}},
        "ganhou": ganhou, "perdeu": perdeu,
        "certo": {q: bool(certo.get(q, False)) for q in alvos},
        "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_acervo_usuario_temporal.json")


if __name__ == "__main__":
    main()
