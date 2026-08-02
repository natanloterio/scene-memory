#!/usr/bin/env python3
"""O ROTEADOR nas 422 inteiras, contra a representacao unica.

TRES BRACOS, todos corrigidos pelo MESMO corretor (o V2, que chaveia na forma da
PERGUNTA). O corretor mudou em a352b24; comparar um braco V1 com um braco V2
mediria a regua e nao o sistema.

  A  tronco       a representacao unica nas 422 — as respostas JA' PUBLICADAS em
                  resultados_benchmark_completo.json, zero chamada de leitor.
  B  roteador     PRIMARIO. `roteador.rota()` decide, so' pelo texto da
                  pergunta, entre as tres rotas que ja' tem numero.
  C  oraculo      REFERENCIA, nao tratamento: o mesmo despacho decidido pelo
                  ROTULO do benchmark. Zero chamada de leitor nova — usa as
                  respostas dos bracos ja' publicados. Existe para responder
                  "quanto custa o regex contra saber o rotulo".

Previsao registrada e commitada ANTES em `previsao_roteador.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_roteador.py
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import recorrigir as R  # noqa: E402
import roteador as RT  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
TOKENS_CONTAGEM = 2048          # o que a celula do top-20 usou
CASA = {"temporal": "temporal-reasoning", "contagem": "multi-session"}

_lock = threading.Lock()
_motivos_leitor: collections.Counter = collections.Counter()
_novas = collections.Counter()


def _cliente_contagem():
    cli = set_token_budget(make_client(MODELO), TOKENS_CONTAGEM)
    cli.think = False
    return cli


def _responder(rot: str, memoria: str, pergunta: str, cli, system: str) -> str:
    """A resposta, contando chamada NOVA e o finish_reason dela.

    O caminho vem de `L.user_leitor` — a mesma funcao que `L.responder` usa para
    montar o pedido. Montar o texto aqui de novo seria ler o cache errado em
    silencio quando um dos dois mudasse.
    """
    caminho = L._cache(L.CACHE_RESPOSTA, cli, system, L.user_leitor(memoria, pergunta))
    nova = not caminho.exists()
    texto = L.responder(memoria, pergunta, cli, system)
    if nova:
        with _lock:
            _novas[rot] += 1
            _motivos_leitor[getattr(cli, "last_finish_reason", None) or "SEM_MOTIVO"] += 1
    return texto


def main() -> None:
    exemplos, notas, cru = carregar()
    ids = sorted(exemplos)
    cli_ex = cliente_de(MODELO, 32768, False)

    rotas = {q: RT.rota(str(exemplos[q].query)) for q in ids}
    oraculo_rota = {
        q: ("temporal" if exemplos[q].category == "temporal-reasoning"
            else "contagem" if (exemplos[q].category == "multi-session"
                                and RT.CONTAGEM.search(str(exemplos[q].query)))
            else "tronco")
        for q in ids}

    print(f"{len(ids)} perguntas\n")
    tab = collections.defaultdict(collections.Counter)
    for q in ids:
        tab[rotas[q]][exemplos[q].category] += 1
    for r in RT.ROTAS:
        print(f"  rota {r:<9} n={sum(tab[r].values()):>4}  {dict(sorted(tab[r].items()))}")

    # ---- 1. as memorias. UNIAO do que o roteador e o oraculo precisam -------
    precisa_temporal = {q for q in ids
                        if "temporal" in (rotas[q], oraculo_rota[q])}
    precisa_contagem = {q for q in ids
                        if "contagem" in (rotas[q], oraculo_rota[q])}

    mem_temporal, sem_datado = {}, []
    for q in sorted(precisa_temporal):
        m = RT.memoria_temporal(exemplos[q], cru[q], cli_ex)
        (mem_temporal.__setitem__(q, m) if m is not None else sem_datado.append(q))

    mem_contagem, cortados = {}, 0
    for q in sorted(precisa_contagem):
        texto, cortou = RT.memoria_contagem(exemplos[q])
        mem_contagem[q] = texto
        cortados += cortou

    print(f"\n  memoria temporal montada para {len(mem_temporal)} "
          f"({len(sem_datado)} sem extracao datada)")
    print(f"  memoria contagem montada para {len(mem_contagem)} "
          f"({cortados} textos cortados em {RT.CHARS_CONTAGEM} chars)")
    print(f"  palavras/memoria: temporal "
          f"{statistics.mean(len(m.split()) for m in mem_temporal.values()):.0f}, "
          f"contagem "
          f"{statistics.mean(len(m.split()) for m in mem_contagem.values()):.0f}, "
          f"tronco "
          f"{statistics.mean(notas[q]['palavras_memoria'] for q in ids):.0f}")

    fora = set(sem_datado) & {q for q in ids if rotas[q] == "temporal"
                              or oraculo_rota[q] == "temporal"}
    if fora:
        print(f"\n  AVISO: {len(fora)} perguntas fora da conta dos tres bracos")
    alvos = [q for q in ids if q not in fora]

    # ---- 2. as respostas ----------------------------------------------------
    local = threading.local()

    def _cli(tokens):
        chave = f"c{tokens}"
        if not hasattr(local, chave):
            setattr(local, chave, L.cliente_leitor() if tokens == 256
                    else _cliente_contagem())
        return getattr(local, chave)

    def _resp_temporal(q):
        return _responder("temporal", mem_temporal[q], str(exemplos[q].query),
                          _cli(256), L.SYSTEM_LEITOR)

    def _resp_contagem(q):
        bruto = _responder("contagem", mem_contagem[q], str(exemplos[q].query),
                           _cli(TOKENS_CONTAGEM), SYSTEM_ENUMERAR_V2)
        return extrair_resposta(bruto)

    qs_t = [q for q in alvos if q in mem_temporal]
    with ThreadPoolExecutor(10) as pool:
        resp_temporal = dict(zip(qs_t, pool.map(_resp_temporal, qs_t)))
    qs_c = [q for q in alvos if q in mem_contagem]
    with ThreadPoolExecutor(10) as pool:
        pares = list(pool.map(_resp_contagem, qs_c))
    resp_contagem = {q: p[0] for q, p in zip(qs_c, pares)}
    sem_linha = [q for q, p in zip(qs_c, pares) if not p[1]]
    resp_tronco = {q: notas[q]["resposta"] for q in alvos}

    print(f"\n  chamadas NOVAS de leitor: {dict(_novas) or 'nenhuma'}   "
          f"finish_reason: {dict(_motivos_leitor) or '(tudo em cache)'}")
    print(f"  respostas sem a linha 'ANSWER:' na rota contagem: "
          f"{len(sem_linha)} de {len(qs_c)}")
    if _motivos_leitor.get("MAX_TOKENS"):
        print("  *** MAX_TOKENS no leitor: a rodada NAO vale, descubra o que cortou")

    POR_ROTA = {"temporal": resp_temporal, "contagem": resp_contagem,
                "tronco": resp_tronco}
    braco = {
        "A_tronco": {q: resp_tronco[q] for q in alvos},
        "B_roteador": {q: POR_ROTA[rotas[q]][q] for q in alvos},
        "C_oraculo": {q: POR_ROTA[oraculo_rota[q]][q] for q in alvos},
    }

    # ---- 3. o corretor V2, o MESMO para os tres ----------------------------
    pares_unicos = sorted({(q, r) for d in braco.values() for q, r in d.items()})
    print(f"\n  corrigindo {len(pares_unicos)} pares unicos (pergunta, resposta) "
          f"com o corretor V2", flush=True)
    with ThreadPoolExecutor(12) as pool:
        vals = list(pool.map(
            lambda p: R._corrigir_novo(str(exemplos[p[0]].query),
                                       str(exemplos[p[0]].gold_answer), p[1]),
            pares_unicos))
    nota = dict(zip(pares_unicos, vals))
    print(f"  finish_reason do corretor: {dict(R._motivos)}")
    if R._motivos.get("MAX_TOKENS"):
        print("  *** MAX_TOKENS no corretor: a rodada NAO vale")

    certo = {n: {q: nota[(q, r)] is True for q, r in d.items()}
             for n, d in braco.items()}
    lex = {n: {q: bool(match(r, str(exemplos[q].gold_answer)))
               for q, r in d.items()} for n, d in braco.items()}

    # ---- 4. os numeros ------------------------------------------------------
    n = len(alvos)
    print(f"\n{'=' * 78}\nOS TRES BRACOS nas {n} perguntas "
          f"(corretor V2 para os tres)\n")
    print(f"  {'braco':<28}{'corretor':>12}{'matcher':>12}")
    for nome in ("A_tronco", "B_roteador", "C_oraculo"):
        c = sum(certo[nome].values())
        m = sum(lex[nome].values())
        print(f"  {nome:<28}{c:>5}/{n} = {c / n:>3.0%}{m:>5}/{n} = {m / n:>3.0%}")

    print(f"\n  {'categoria':<28}{'n':>5}{'tronco':>10}{'roteador':>10}"
          f"{'oraculo':>10}{'delta B-A':>11}")
    for cat in sorted({exemplos[q].category for q in alvos}):
        cid = [q for q in alvos if exemplos[q].category == cat]
        a = sum(certo["A_tronco"][q] for q in cid)
        b = sum(certo["B_roteador"][q] for q in cid)
        c = sum(certo["C_oraculo"][q] for q in cid)
        print(f"  {cat:<28}{len(cid):>5}{a / len(cid):>9.0%}{b / len(cid):>10.0%}"
              f"{c / len(cid):>10.0%}{b - a:>+11d}")

    print(f"\n  DECOMPOSICAO POR ROTA (o efeito atribuivel: quais perguntas foram "
          f"roteadas)\n  {'rota':<12}{'n':>5}{'tronco':>10}{'roteador':>11}"
          f"{'ganhou':>9}{'perdeu':>9}{'saldo':>8}")
    por_rota = {}
    for r in RT.ROTAS:
        rid = [q for q in alvos if rotas[q] == r]
        a = sum(certo["A_tronco"][q] for q in rid)
        b = sum(certo["B_roteador"][q] for q in rid)
        g = [q for q in rid if certo["B_roteador"][q] and not certo["A_tronco"][q]]
        p = [q for q in rid if not certo["B_roteador"][q] and certo["A_tronco"][q]]
        por_rota[r] = {"n": len(rid), "tronco": a, "roteador": b,
                       "ganhou": g, "perdeu": p}
        print(f"  {r:<12}{len(rid):>5}{a / len(rid):>9.0%}{b / len(rid):>10.0%}"
              f"{len(g):>9}{len(p):>9}{b - a:>+8d}")

    # ---- 5. as barras, contra o que foi declarado ANTES ---------------------
    tot_a = sum(certo["A_tronco"].values())
    tot_b = sum(certo["B_roteador"].values())
    tot_c = sum(certo["C_oraculo"].values())

    roubadas = [q for q in alvos if rotas[q] != "tronco"
                and exemplos[q].category != CASA[rotas[q]]]
    ra = sum(certo["A_tronco"][q] for q in roubadas)
    rb = sum(certo["B_roteador"][q] for q in roubadas)

    barras = {
        "B1 o roteador supera a representacao unica": {
            "barra": "morre se o ganho nas 422 for <= +12 perguntas",
            "medido": f"{tot_b} contra {tot_a} = {tot_b - tot_a:+d} perguntas "
                      f"({(tot_b - tot_a) / n:+.1%})",
            "resultado": "PASSOU" if tot_b - tot_a > 12 else "FALSIFICADA"},
        "B2 o gatilho por forma nao e' caro": {
            "barra": f"morre se, nas {len(roubadas)} perguntas que o gatilho "
                     f"arranca da categoria de casa da rota, o roteador acertar "
                     f">= 6 a menos que o tronco",
            "medido": f"tronco {ra}/{len(roubadas)}, roteador "
                      f"{rb}/{len(roubadas)} = {rb - ra:+d}",
            "resultado": "PASSOU" if rb - ra > -6 else "FALSIFICADA"},
        "B3 o regex substitui o rotulo": {
            "barra": "morre se o roteador por forma ficar > 8 perguntas abaixo "
                     "do oraculo de categoria",
            "medido": f"roteador {tot_b}, oraculo {tot_c} = {tot_b - tot_c:+d}",
            "resultado": "PASSOU" if tot_b - tot_c >= -8 else "FALSIFICADA"},
        "B4 guarda de truncagem e de linha ANSWER": {
            "barra": "qualquer MAX_TOKENS invalida a rodada; respostas sem a "
                     "linha ANSWER contadas sempre",
            "medido": f"leitor {dict(_motivos_leitor) or 'tudo em cache'}, "
                      f"corretor {dict(R._motivos)}, sem linha ANSWER "
                      f"{len(sem_linha)}/{len(qs_c)}",
            "resultado": "PASSOU" if not (_motivos_leitor.get("MAX_TOKENS")
                                          or R._motivos.get("MAX_TOKENS"))
                         else "RODADA INVALIDA"},
    }
    print(f"\n  AS BARRAS (previsao_roteador.json, commitada antes)")
    for nome, v in barras.items():
        print(f"    {nome:<46}{v['resultado']:<16}{v['medido']}")

    print(f"\n  as {len(roubadas)} roubadas, uma a uma:")
    for r in ("contagem", "temporal"):
        sub = [q for q in roubadas if rotas[q] == r]
        aa = sum(certo["A_tronco"][q] for q in sub)
        bb = sum(certo["B_roteador"][q] for q in sub)
        print(f"    -> rota {r:<9} {len(sub):>3} perguntas   tronco {aa:>3}   "
              f"roteador {bb:>3}   {bb - aa:+d}")
    for q in roubadas:
        if certo["A_tronco"][q] != certo["B_roteador"][q]:
            sinal = "GANHOU" if certo["B_roteador"][q] else "PERDEU"
            print(f"      {sinal} {q} [{exemplos[q].category} -> {rotas[q]}] "
                  f"{str(exemplos[q].query)[:60]!r}")

    destino = HERE / "resultados_roteador.json"
    destino.write_text(json.dumps({
        "n": n, "fora_da_conta": sorted(fora),
        "barras": barras,
        "totais": {"A_tronco": tot_a, "B_roteador": tot_b, "C_oraculo": tot_c,
                   "matcher": {k: sum(v.values()) for k, v in lex.items()}},
        "rota_por_pergunta": {q: rotas[q] for q in alvos},
        "oraculo_por_pergunta": {q: oraculo_rota[q] for q in alvos},
        "por_rota": {r: {k: (v if not isinstance(v, list) else v)
                         for k, v in d.items()} for r, d in por_rota.items()},
        "por_categoria": {
            cat: {nome: sum(certo[nome][q] for q in alvos
                            if exemplos[q].category == cat)
                  for nome in braco}
            | {"n": sum(1 for q in alvos if exemplos[q].category == cat)}
            for cat in sorted({exemplos[q].category for q in alvos})},
        "roubadas": {
            "ids": roubadas, "tronco": ra, "roteador": rb,
            # o grupo que a previsao apontou como o risco: perguntas de sessao
            # unica jogadas num palheiro de 39 mil palavras
            "por_grupo": {
                f"{exemplos[q].category} -> {rotas[q]}": None for q in roubadas} | {
                f"{cat} -> {r}": {
                    "n": len(g),
                    "tronco": sum(certo["A_tronco"][x] for x in g),
                    "roteador": sum(certo["B_roteador"][x] for x in g)}
                for (cat, r), g in {
                    k: [q for q in roubadas
                        if (exemplos[q].category, rotas[q]) == k]
                    for k in {(exemplos[q].category, rotas[q]) for q in roubadas}
                }.items()}},
        "abstencao_abs": {
            "n": sum(1 for q in alvos if q.endswith("_abs")),
            "tronco": sum(certo["A_tronco"][q] for q in alvos if q.endswith("_abs")),
            "roteador": sum(certo["B_roteador"][q] for q in alvos
                            if q.endswith("_abs"))},
        "certo": certo, "matcher_por_pergunta": lex,
        "respostas": braco,
        "chamadas_novas_leitor": dict(_novas),
        "finish_reason_leitor": dict(_motivos_leitor),
        "finish_reason_corretor": dict(R._motivos),
        "sem_linha_answer": sem_linha,
        "cortados_em_chars": cortados,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
