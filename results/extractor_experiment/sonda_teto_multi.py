#!/usr/bin/env python3
"""O TETO das 133 multi-session — a unica categoria sem um.

A e2e faz 115/133 = 86% (2688ca8) e a referencia existe so' para o subconjunto
contagem (97/113 sob V3). A regra do relatorio consolidado — sem teto ao lado,
o numero nao entra na tabela — deixou a MAIOR categoria do benchmark fora da
propria tabela. Este script fecha o buraco, com o protocolo do teto_quatro
(eed23c0): evidencia = texto CRU das sessoes de ouro, braco com raciocinio,
corretor V3, matcher lado a lado, guardas de saida.

TRES DESVIOS, declarados ANTES em previsao_teto_multi_133.json:

  D1  o leitor e' O DE HOJE de cada rota, nao um leitor unico. O sistema que
      faz 115/133 e' o roteador: contagem (regex AGREGACAO) vai para
      SYSTEM_ENUMERAR_V2 + extrair_resposta — a receita EXATA de
      sonda_teto_contagem, entao o cache do leitor reproduz o braco publicado —
      e as nao-contagem vao para o SYSTEM do projeto. Um teto tem que limitar
      o sistema de hoje, e o sistema de hoje despacha por forma de pergunta.
  D2  SEM data. Datas em multi-sessao custaram -3 e -9 (licao 2) e o sistema
      de hoje nao data esta categoria. Texto cru puro.
  D3  8192 tokens de saida com think=True contra 256 do benchmark completo.
      Confundimento declarado: "teto menos hoje" nao e' puramente evidencia.

GUARDA DE SAIDA (barras, nao comentarios): respostas vazias e acima de 60
palavras contadas — braco com mais de 15% de longas NAO vale como teto;
gradings sem nota exigido 0; sem_linha_answer reportado na rota contagem;
finish_reason registrado em toda chamada NOVA (fora do cache) — MAX_TOKENS
invalida o braco ate' se explicar o corte.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_teto_multi.py [--dry] [--licenca]
     --dry monta as memorias e reporta contagens e acertos de cache,
     sem UMA chamada de modelo.
     --licenca e' o braco teto_multi_licenca (previsao em af4e927): a UNICA
     variavel contra o braco base e' a LICENCA de abstencao no system da rota
     contagem — exatamente o leitor de hoje (sistema.py LEITOR['contagem']).
     Escreve em resultados_teto_multi_licenca.json.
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

import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402
from sonda_escada import LICENCA  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
TOKENS_PENSANDO = 8192
TOKENS_CORRETOR = 2048    # o mesmo cliente sem think dos irmaos desta sonda
CHARS_MAX = 120000        # teto de contexto; quanto foi cortado e' reportado
PALAVRAS_LONGA = 60       # acima disto a resposta e' suspeita de rascunho
FRACAO_LONGA_MAX = 0.15   # barra declarada antes: braco acima disto nao vale

E2E = HERE / "resultados_e2e.json"   # o HOJE, por pergunta, ja' sob V3


def cliente(tokens: int, pensar: bool):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = pensar
    return cli


def memoria_de(exemplo, cru_item) -> str:
    """Texto CRU das sessoes de ouro, sem data (D2), sem extracao, sem corte."""
    sids = set(cru_item.get("answer_session_ids", []))
    return "\n\n".join(u.text for u in exemplo.units if u.session_id in sids)


def main() -> None:
    dry = "--dry" in sys.argv
    licenca = "--licenca" in sys.argv
    exemplos, notas, cru = carregar()
    alvos = sorted(q for q, n in notas.items() if n["categoria"] == CATEGORIA)
    rota = {q: ("contagem" if AGREGACAO.search(str(exemplos[q].query))
                else "projeto") for q in alvos}

    hoje = {q: bool(v) for q, v in
            json.loads(E2E.read_text(encoding="utf-8"))["certo"].items()
            if q in set(alvos)}

    memorias, cortados, vazias = {}, 0, []
    for qid in alvos:
        texto = memoria_de(exemplos[qid], cru[qid])
        if len(texto) > CHARS_MAX:
            cortados += 1
            texto = texto[:CHARS_MAX]
        if not texto.strip():
            vazias.append(qid)
        memorias[qid] = texto

    n = len(alvos)
    n_cont = sum(1 for q in alvos if rota[q] == "contagem")
    pal = statistics.mean(len(memorias[q].split()) for q in alvos)
    print(f"{CATEGORIA}: {n} perguntas — {n_cont} na rota contagem, "
          f"{n - n_cont} na rota projeto (D1)")
    print(f"  hoje (e2e, V3): {sum(hoje.get(q, False) for q in alvos)}/{n}")
    print(f"  palavras do texto CRU das sessoes de evidencia: {pal:.0f}")
    if cortados:
        print(f"  {cortados} textos cortados em {CHARS_MAX} caracteres")
    if vazias:
        print(f"  {len(vazias)} memorias vazias (abstencao sem sessao de "
              f"evidencia declarada): {vazias}")

    sistema_de = {"contagem": SYSTEM_ENUMERAR_V2 + (LICENCA if licenca else ""),
                  "projeto": SYSTEM_PROJETO}
    if licenca:
        print("  braco teto_multi_licenca: LICENCA de abstencao no system da "
              "rota contagem — unica variavel contra o braco base")
    local = threading.local()

    def _cli(pensar):
        nome = "cp" if pensar else "cs"
        if not hasattr(local, nome):
            setattr(local, nome,
                    cliente(TOKENS_PENSANDO if pensar else TOKENS_CORRETOR,
                            pensar))
        return getattr(local, nome)

    if dry:
        sonda = cliente(TOKENS_PENSANDO, True)
        hits = sum(1 for q in alvos if L._cache(
            L.CACHE_RESPOSTA, sonda, sistema_de[rota[q]],
            L.user_leitor(memorias[q], str(exemplos[q].query))).exists())
        print(f"\n  DRY: {hits}/{n} respostas do leitor ja' em cache "
              f"(chamadas novas: {n - hits}); zero chamada feita")
        return

    trava = threading.Lock()
    finish = {}

    def responder(qid: str) -> str:
        cli = _cli(True)
        sistema = sistema_de[rota[qid]]
        user = L.user_leitor(memorias[qid], str(exemplos[qid].query))
        novo = not L._cache(L.CACHE_RESPOSTA, cli, sistema, user).exists()
        texto = L.responder(memorias[qid], str(exemplos[qid].query), cli, sistema)
        if novo:
            razao = getattr(cli, "last_finish_reason", None)
            with trava:
                finish[qid] = razao
        return texto

    with ThreadPoolExecutor(12) as pool:
        brutas = list(pool.map(responder, alvos))

    respostas, sem_linha = {}, 0
    for qid, bruto in zip(alvos, brutas):
        if rota[qid] == "contagem":
            resposta, tinha = extrair_resposta(bruto)
            sem_linha += 0 if tinha else 1
            respostas[qid] = (resposta or "").strip()
        else:
            respostas[qid] = (bruto or "").strip()

    with ThreadPoolExecutor(12) as pool:
        avaliadas = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), respostas[q],
                                 _cli(False)), alvos))

    certo = {q: (a is True) for q, a in zip(alvos, avaliadas)}
    casador = {q: bool(match(respostas[q], str(exemplos[q].gold_answer)))
               for q in alvos}
    n_vazias = sum(1 for q in alvos if not respostas[q])
    n_longas = sum(1 for q in alvos
                   if len(respostas[q].split()) > PALAVRAS_LONGA)
    n_sem_nota = sum(1 for a in avaliadas if a is None)
    ruins = {r for r in finish.values() if r and "MAX_TOKENS" in str(r)}

    print(f"\n  guarda: vazias {n_vazias}, longas(>{PALAVRAS_LONGA} palavras) "
          f"{n_longas} = {n_longas/n:.0%}, sem nota {n_sem_nota}, "
          f"sem linha ANSWER (rota contagem) {sem_linha}")
    print(f"  finish_reason das {len(finish)} chamadas novas: "
          f"{sorted({str(r) for r in finish.values()})}")
    if n_longas / n > FRACAO_LONGA_MAX:
        print("  ATENCAO: longas acima da barra de 15% — braco NAO vale como teto")
    if ruins:
        print("  ATENCAO: MAX_TOKENS em chamada nova — braco invalido ate' "
              "se explicar o corte")

    h = sum(hoje.get(q, False) for q in alvos)
    t = sum(certo[q] for q in alvos)
    m = sum(casador[q] for q in alvos)
    print(f"\n  {'hoje (e2e, roteador)':<28}{h:>4}/{n} = {h/n:>4.0%}")
    print(f"  {'TETO (ouro + raciocinio)':<28}{t:>4}/{n} = {t/n:>4.0%}"
          f"   {t - h:+d}     matcher {m/n:.0%}")
    por_rota = {}
    for r in ("contagem", "projeto"):
        qs = [q for q in alvos if rota[q] == r]
        por_rota[r] = {"n": len(qs),
                       "hoje": sum(hoje.get(q, False) for q in qs),
                       "teto": sum(certo[q] for q in qs),
                       "matcher": sum(casador[q] for q in qs)}
        print(f"    rota {r:<10} hoje {por_rota[r]['hoje']:>3}/{len(qs)}   "
              f"teto {por_rota[r]['teto']:>3}/{len(qs)}")
    print(f"  fora de alcance {n - t} perguntas = {(n - t)/n:.0%}")
    if t < h:
        print("  BARRA DE VALIDADE ROMPIDA: teto abaixo do sistema de hoje — "
              "MEDICAO QUEBRADA, nunca 'teto'")

    destino = HERE / ("resultados_teto_multi_licenca.json" if licenca
                      else "resultados_teto_multi_133.json")
    destino.write_text(json.dumps({
        "n": n, "hoje": h, "teto": t, "matcher": m,
        "por_rota": por_rota,
        "palavras_memoria": round(pal), "cortados": cortados,
        "memorias_vazias": vazias,
        "guardas": {"vazias": n_vazias, "longas": n_longas,
                    "fracao_longas": n_longas / n, "sem_nota": n_sem_nota,
                    "sem_linha_answer": sem_linha,
                    "finish_reason_novas": {q: str(r) for q, r in finish.items()}},
        "rota": rota,
        "hoje_por_pergunta": {q: hoje.get(q, False) for q in alvos},
        "certo": certo, "matcher_por_pergunta": casador,
        "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
