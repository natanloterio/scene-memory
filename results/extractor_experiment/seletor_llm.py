#!/usr/bin/env python3
"""O SELETOR LLM SESSAO A SESSAO — o limite superior de qualquer recuperador.

Uma pergunta ao modelo por sessao: "esta sessao pode conter instancias de X?".
Caro por construcao (~49 chamadas por pergunta contra uma busca BM25 que custa
zero), e e' por isso que vale medir: se nem lendo TODAS as sessoes com o modelo
a cobertura passa do que o BM25 entrega de graca, os 12 pontos entre 70% e o
teto de 82% nao sao alcancaveis por este caminho, e a busca esta resolvida.

ZERO CHAMADA DE LEITOR. So' COBERTURA — quantas perguntas tem TODAS as suas
sessoes de ouro dentro do top-k do ranking do seletor. Cobertura e' o
pre-requisito do acerto e custa uma fracao dele. Um seletor que nao melhora a
cobertura nao pode melhorar o acerto por recuperacao, e medir acerto antes de
medir cobertura seria pagar cinco vezes para descobrir a mesma coisa.

ALVO PRIMEIRO: as 24 perguntas de contagem cujo ouro NAO esta no top-10 do
BM25 (`alvos_acervo.descobertas()`). E' onde o efeito pode existir. As outras 89
o BM25 ja' cobre, e medi-las antes seria pagar para confirmar o que ja' se sabe.
So' se pagar nas 24 e' que as 89 entram (--alvo=113).

REGRAS DE LEITURA, todas fixadas antes de qualquer chamada:

  ordenacao      score decrescente; empate desfeito pelo rank do BM25 crescente.
                 O desempate e' declarado porque um score de 0 a 100 sai grosso
                 (0, 10, 90, 95) e empate e' o caso comum, nao a excecao.
  coberta em k   TODAS as sessoes de ouro da pergunta dentro do top-k. Parcial
                 nao conta: a pergunta e' de CONTAGEM e faltar uma sessao e'
                 errar o numero.
  sem SCORE      score -1, abaixo de tudo, desempate pelo BM25. CONTADO e
                 reportado — resposta sem a linha esperada e' o defeito que ja'
                 quase publicou "raciocinio custa 15 perguntas" nesta bancada.
  bloqueada      idem, contada a' parte.
  truncagem      finish_reason != STOP e' CONTADO. Se houver, o braco nao vale
                 ate' se descobrir o que cortou.

O texto da sessao vai truncado nos MESMOS 24000 caracteres do extrator da
bancada. Nao e' escolha nova: e' a mesma entrada que os outros bracos veem, e
mudar a janela junto com o recuperador mediria as duas coisas de uma vez.

Uso: /home/loterio/anaconda3/bin/python3 .../seletor_llm.py [--alvo=24|113]
                                                            [--workers=32]
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from alvos_acervo import carregar_tudo, descobertas  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
TOKENS = 128
UNIT_CHARS = 24000
CACHE = HERE / "cache-seletor-vertex_gemini-3-flash-preview"

SYSTEM = (
    "You decide whether ONE conversation session could contain evidence for a "
    "question about the user's history.\n"
    "\n"
    "You see the question and the full text of a single session. Sessions are "
    "independent, and the answer may need several of them — judge only this "
    "one, on its own.\n"
    "\n"
    "Reply with EXACTLY one line and nothing else:\n"
    "SCORE: <integer 0-100>\n"
    "\n"
    "100 — this session clearly contains an instance of what the question asks "
    "about, or a fact the answer needs.\n"
    "50 — it plausibly does, but the mention is indirect.\n"
    "0 — nothing here bears on the question.\n"
    "\n"
    "Be generous with anything the question would COUNT: an instance mentioned "
    "in passing counts the same as one described at length. Be strict with a "
    "session that only shares the topic without containing an instance. Use the "
    "whole range — do not give every session the same score."
)

LINHA = re.compile(r"SCORE:\s*(-?\d+)", re.I)
# O SEGUNDO CRITERIO, e nao um relaxamento da guarda.
#
# A regra declarada antes dizia: resposta sem a linha SCORE vale -1. Ela existe
# para pegar saida quebrada. As 82 que ela pegou na rodada das 24 NAO estao
# quebradas — sao a string "0". O pedido termina em "SCORE:" e o modelo
# completou a frase com o numero, sem repetir o rotulo. Chamar isso de
# "resposta ausente" e joga-la para baixo de tudo e' o parser errando, nao o
# modelo. E' o mesmo falso positivo de truncagem que ja' quase invalidou um
# braco aqui: verifique o que veio antes de invalidar.
#
# O criterio declarado CONTINUA sendo reportado. Os dois aparecem lado a lado,
# como o corretor LLM e o substring_match_relaxed, e a conclusao so' vale se
# sobreviver aos dois.
NUMERO_SO = re.compile(r"^\s*(-?\d+)\s*$")


def build_user_de(pergunta: str):
    """Fecha sobre a pergunta: a chave do cache vem do pedido REAL, e a
    pergunta esta DENTRO do pedido, entao ela entra na chave sozinha."""
    def build_user(texto: str) -> str:
        return f"QUESTION:\n{pergunta}\n\nSESSION:\n{texto}\n\nSCORE:"
    return build_user


def alvos_de(exemplos, bruto) -> list[str]:
    fora, dentro = descobertas(exemplos, bruto)
    escolha = next((a.split("=", 1)[1] for a in sys.argv[1:]
                    if a.startswith("--alvo=")), "24")
    if escolha == "24":
        return fora
    if escolha == "113":
        return sorted(fora + dentro)
    raise SystemExit(f"--alvo={escolha}? so' 24 ou 113")


def pontuar(exemplos, alvos, trabalhadores: int) -> None:
    """Enche o cache. Retoma: arquivo que existe nao e' repontuado."""
    CACHE.mkdir(exist_ok=True)
    modelo_cli = cliente_de(MODELO, TOKENS, False)
    pendentes, ja_tem = [], 0
    for qid in alvos:
        build_user = build_user_de(str(exemplos[qid].query))
        for unidade in exemplos[qid].units:
            alvo = caminho(CACHE, qid, unidade, modelo_cli, SYSTEM, build_user,
                           UNIT_CHARS)
            if alvo.exists():
                ja_tem += 1
            else:
                pendentes.append((qid, unidade))
    total = ja_tem + len(pendentes)
    print(f"{len(alvos)} perguntas x TODAS as sessoes = {total} chamadas "
          f"({total / max(len(alvos), 1):.0f} por pergunta)")
    print(f"ja' em cache: {ja_tem}   a pontuar: {len(pendentes)}", flush=True)
    if not pendentes:
        return

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_de(MODELO, TOKENS, False)
        return local.c

    def _pontua(item) -> int:
        qid, unidade = item
        cli = _cli()
        build_user = build_user_de(str(exemplos[qid].query))
        alvo = caminho(CACHE, qid, unidade, cli, SYSTEM, build_user, UNIT_CHARS)
        if alvo.exists():
            return 0
        try:
            texto = cli.complete(SYSTEM, build_user(unidade.text[:UNIT_CHARS]))
            bloqueio = None
        except Exception as err:                          # noqa: BLE001
            if type(err).__name__ != "ConteudoBloqueado":
                raise
            texto, bloqueio = "", getattr(err, "motivo", "?")
        alvo.write_text(json.dumps({
            "texto": texto,
            "bloqueado": bloqueio,
            "finish_reason": getattr(cli, "last_finish_reason", None),
            "usage": dict(getattr(cli, "last_usage", {}) or {}),
        }, ensure_ascii=False), encoding="utf-8")
        return 1

    inicio, feitos, falhas = time.time(), 0, 0
    with ThreadPoolExecutor(trabalhadores) as pool:
        futuros = [pool.submit(_pontua, item) for item in pendentes]
        for futuro in as_completed(futuros):
            try:
                feitos += futuro.result()
            except Exception as err:                      # noqa: BLE001
                falhas += 1
                if falhas <= 5:
                    print(f"  FALHA {type(err).__name__}: {err}", flush=True)
            passo = feitos + falhas
            if passo % 200 == 0:
                minutos = (time.time() - inicio) / 60
                taxa = passo / max(minutos, 1e-9)
                print(f"  {passo}/{len(pendentes)}  {taxa:.0f}/min  faltam "
                      f"~{(len(pendentes) - passo) / max(taxa, 1e-9):.0f} min",
                      flush=True)
    minutos = (time.time() - inicio) / 60
    print(f"pontuadas {feitos}, falhas {falhas}, em {minutos:.1f} min")


def ler_scores(exemplos, alvos, modelo_cli):
    """({qid: {unit_id: score}} estrito, o mesmo tolerante, contadores)."""
    estrito, tolerante = {}, {}
    d_cont = {"sem_linha_score": 0, "numero_sem_rotulo": 0, "ilegivel": 0,
              "bloqueadas": 0, "finish_reason_nao_stop": 0, "sem_cache": 0}
    for qid in alvos:
        build_user = build_user_de(str(exemplos[qid].query))
        est, tol = {}, {}
        for unidade in exemplos[qid].units:
            alvo = caminho(CACHE, qid, unidade, modelo_cli, SYSTEM, build_user,
                           UNIT_CHARS)
            if not alvo.exists():
                d_cont["sem_cache"] += 1
                est[unidade.id] = tol[unidade.id] = -1
                continue
            d = json.loads(alvo.read_text(encoding="utf-8"))
            if d.get("bloqueado"):
                d_cont["bloqueadas"] += 1
            if d.get("finish_reason") not in (None, "STOP"):
                d_cont["finish_reason_nao_stop"] += 1
            texto = d.get("texto") or ""
            achado = LINHA.search(texto)
            if achado:
                est[unidade.id] = tol[unidade.id] = _clamp(achado.group(1))
                continue
            d_cont["sem_linha_score"] += 1
            est[unidade.id] = -1
            nu = NUMERO_SO.match(texto)
            if nu:
                d_cont["numero_sem_rotulo"] += 1
                tol[unidade.id] = _clamp(nu.group(1))
            else:
                d_cont["ilegivel"] += 1
                tol[unidade.id] = -1
        estrito[qid], tolerante[qid] = est, tol
    return estrito, tolerante, d_cont


def _clamp(bruto: str) -> int:
    return max(0, min(100, int(bruto)))


def main() -> None:
    trabalhadores = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                              if a.startswith("--workers=")), "32"))
    exemplos, bruto = carregar_tudo()
    alvos = alvos_de(exemplos, bruto)
    rotulo = next((a.split("=", 1)[1] for a in sys.argv[1:]
                   if a.startswith("--alvo=")), "24")

    pontuar(exemplos, alvos, trabalhadores)

    modelo_cli = cliente_de(MODELO, TOKENS, False)
    estrito, tolerante, cont = ler_scores(exemplos, alvos, modelo_cli)
    total_ch = sum(len(exemplos[q].units) for q in alvos)
    print(f"\nDEFEITOS de {total_ch} chamadas")
    for chave, valor in cont.items():
        print(f"  {chave:<26}{valor:>6}")
    if cont["finish_reason_nao_stop"]:
        print("  BRACO INVALIDO ate' descobrir o que cortou.")

    retriever = make_retriever("bm25")
    KS = (5, 10, 20, 30)
    por_pergunta = {}
    for qid in alvos:
        exemplo = exemplos[qid]
        rank_bm25 = {r.unit_id: i for i, r in enumerate(
            retriever.retrieve(exemplo.units, exemplo.query, len(exemplo.units)))}
        ouro = set(bruto[qid].get("answer_session_ids", []))
        linha = {"n_sessoes": len(exemplo.units), "n_ouro": len(ouro),
                 "rank_bm25_do_ouro": sorted(
                     rank_bm25[u.id] + 1 for u in exemplo.units
                     if u.session_id in ouro)}
        for rotulo_p, tabela in (("estrito", estrito), ("tolerante", tolerante)):
            ordem = sorted(exemplo.units,
                           key=lambda u: (-tabela[qid].get(u.id, -1),
                                          rank_bm25.get(u.id, len(exemplo.units))))
            linha[f"rank_llm_do_ouro_{rotulo_p}"] = sorted(
                i + 1 for i, u in enumerate(ordem) if u.session_id in ouro)
            linha[f"palavras_top10_{rotulo_p}"] = len(
                " ".join(u.text for u in ordem[:10]).split())
            linha[f"palavras_top20_{rotulo_p}"] = len(
                " ".join(u.text for u in ordem[:20]).split())
        linha["scores_do_ouro"] = sorted(
            tolerante[qid].get(u.id, -1) for u in exemplo.units
            if u.session_id in ouro)
        linha["acima_de_50"] = sum(v >= 50 for v in tolerante[qid].values())
        por_pergunta[qid] = linha

    def _plena(ranks: list[int], n_ouro: int, k: int) -> bool:
        """TODAS as sessoes de ouro dentro do top-k. Ouro ausente do acervo
        NUNCA conta como coberto — e' o caso que um `max()` sobre lista curta
        esconderia."""
        return bool(ranks) and len(ranks) == n_ouro and max(ranks) <= k

    def cobertura(campo: str, k: int) -> float:
        return statistics.mean(float(_plena(d[campo], d["n_ouro"], k))
                               for d in por_pergunta.values())

    n = len(alvos)
    distrib = [v for qid in alvos for v in tolerante[qid].values()]
    print(f"\nDISTRIBUICAO DOS SCORES, leitura tolerante ({len(distrib)} sessoes)")
    for corte in (100, 90, 75, 50, 25, 1, 0):
        marca = sum(v >= corte for v in distrib)
        print(f"  >= {corte:>3}: {marca:>5}  ({marca / len(distrib):>5.1%})")
    print(f"  sessoes com score >= 50, por pergunta: "
          f"{statistics.mean(d['acima_de_50'] for d in por_pergunta.values()):.1f}"
          f"   sessoes de OURO por pergunta: "
          f"{statistics.mean(d['n_ouro'] for d in por_pergunta.values()):.1f}")
    ouro_zero = sum(v <= 0 for d in por_pergunta.values()
                    for v in d["scores_do_ouro"])
    ouro_total = sum(len(d["scores_do_ouro"]) for d in por_pergunta.values())
    print(f"  sessoes de OURO que o seletor pontuou 0: {ouro_zero}/{ouro_total}"
          f"  ({ouro_zero / max(ouro_total, 1):.0%}) <- a recall do seletor")

    print(f"\nCOBERTURA — TODAS as sessoes de ouro dentro do top-k ({n} perguntas)")
    print(f"  {'k':>4}{'LLM estrito':>16}{'LLM tolerante':>16}{'BM25':>10}")
    for k in KS:
        print(f"  {k:>4}{cobertura('rank_llm_do_ouro_estrito', k):>15.0%}"
              f"{cobertura('rank_llm_do_ouro_tolerante', k):>16.0%}"
              f"{cobertura('rank_bm25_do_ouro', k):>10.0%}")
    for rotulo_p in ("estrito", "tolerante"):
        print(f"  palavras cruas ({rotulo_p}) top-10: "
              f"{statistics.mean(d[f'palavras_top10_{rotulo_p}'] for d in por_pergunta.values()):.0f}"
              f"   top-20: "
              f"{statistics.mean(d[f'palavras_top20_{rotulo_p}'] for d in por_pergunta.values()):.0f}")

    destino = HERE / f"resultados_seletor_llm_{rotulo}.json"
    destino.write_text(json.dumps({
        "alvo": rotulo, "n": n, "modelo": MODELO,
        "defeitos": {**cont, "chamadas": total_ch},
        "cobertura_llm_estrito": {
            str(k): cobertura("rank_llm_do_ouro_estrito", k) for k in KS},
        "cobertura_llm_tolerante": {
            str(k): cobertura("rank_llm_do_ouro_tolerante", k) for k in KS},
        "cobertura_bm25": {
            str(k): cobertura("rank_bm25_do_ouro", k) for k in KS},
        "palavras": {
            f"top{k}_{p}": statistics.mean(
                d[f"palavras_top{k}_{p}"] for d in por_pergunta.values())
            for k in (10, 20) for p in ("estrito", "tolerante")},
        "ouro_pontuado_zero": [ouro_zero, ouro_total],
        "por_pergunta": por_pergunta,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
