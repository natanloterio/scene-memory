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
    """{qid: {unit_id: score}} mais os contadores de defeito."""
    scores, sem_linha, bloqueadas, cortadas, faltando = {}, 0, 0, 0, 0
    for qid in alvos:
        build_user = build_user_de(str(exemplos[qid].query))
        por_unidade = {}
        for unidade in exemplos[qid].units:
            alvo = caminho(CACHE, qid, unidade, modelo_cli, SYSTEM, build_user,
                           UNIT_CHARS)
            if not alvo.exists():
                faltando += 1
                por_unidade[unidade.id] = -1
                continue
            d = json.loads(alvo.read_text(encoding="utf-8"))
            if d.get("bloqueado"):
                bloqueadas += 1
            if d.get("finish_reason") not in (None, "STOP"):
                cortadas += 1
            achado = LINHA.search(d.get("texto") or "")
            if not achado:
                sem_linha += 1
                por_unidade[unidade.id] = -1
                continue
            por_unidade[unidade.id] = max(0, min(100, int(achado.group(1))))
        scores[qid] = por_unidade
    return scores, sem_linha, bloqueadas, cortadas, faltando


def main() -> None:
    trabalhadores = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                              if a.startswith("--workers=")), "32"))
    exemplos, bruto = carregar_tudo()
    alvos = alvos_de(exemplos, bruto)
    rotulo = next((a.split("=", 1)[1] for a in sys.argv[1:]
                   if a.startswith("--alvo=")), "24")

    pontuar(exemplos, alvos, trabalhadores)

    modelo_cli = cliente_de(MODELO, TOKENS, False)
    scores, sem_linha, bloqueadas, cortadas, faltando = ler_scores(
        exemplos, alvos, modelo_cli)
    total_ch = sum(len(exemplos[q].units) for q in alvos)
    print(f"\nDEFEITOS  sem a linha SCORE: {sem_linha}/{total_ch}"
          f"   bloqueadas: {bloqueadas}   finish_reason != STOP: {cortadas}"
          f"   sem cache: {faltando}")
    if cortadas:
        print("  BRACO INVALIDO ate' descobrir o que cortou.")

    retriever = make_retriever("bm25")
    por_pergunta, distrib = {}, []
    for qid in alvos:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        rank_bm25 = {r.unit_id: i for i, r in enumerate(
            retriever.retrieve(exemplo.units, exemplo.query, len(exemplo.units)))}
        ordem = sorted(
            exemplo.units,
            key=lambda u: (-scores[qid].get(u.id, -1),
                           rank_bm25.get(u.id, len(exemplo.units))))
        ouro = set(bruto[qid].get("answer_session_ids", []))
        distrib += list(scores[qid].values())
        por_pergunta[qid] = {
            "n_sessoes": len(exemplo.units),
            "n_ouro": len(ouro),
            "ordem_llm": [u.session_id for u in ordem],
            "rank_llm_do_ouro": sorted(
                i + 1 for i, u in enumerate(ordem) if u.session_id in ouro),
            "rank_bm25_do_ouro": sorted(
                rank_bm25[u.id] + 1 for u in exemplo.units
                if u.session_id in ouro),
            "palavras_top10": len(" ".join(
                u.text for u in ordem[:10]).split()),
            "palavras_top20": len(" ".join(
                u.text for u in ordem[:20]).split()),
            "acima_de_50": sum(v >= 50 for v in scores[qid].values()),
        }

    def _plena(ranks: list[int], n_ouro: int, k: int) -> bool:
        """TODAS as sessoes de ouro dentro do top-k. Ouro ausente do acervo
        NUNCA conta como coberto — e' o caso que um `max()` sobre lista curta
        esconderia."""
        return bool(ranks) and len(ranks) == n_ouro and max(ranks) <= k

    def cobertura(k: int) -> float:
        return statistics.mean(
            float(_plena(d["rank_llm_do_ouro"], d["n_ouro"], k))
            for d in por_pergunta.values())

    def cobertura_bm25(k: int) -> float:
        return statistics.mean(
            float(_plena(d["rank_bm25_do_ouro"], d["n_ouro"], k))
            for d in por_pergunta.values())

    n = len(alvos)
    print(f"\nDISTRIBUICAO DOS SCORES ({len(distrib)} sessoes)")
    for corte in (100, 90, 75, 50, 25, 10, 1):
        print(f"  >= {corte:>3}: {sum(v >= corte for v in distrib):>5}"
              f"  ({sum(v >= corte for v in distrib)/len(distrib):>5.1%})")
    print(f"  sessoes com score >= 50, por pergunta: "
          f"{statistics.mean(d['acima_de_50'] for d in por_pergunta.values()):.1f}")

    print(f"\nCOBERTURA — TODAS as sessoes de ouro dentro do top-k ({n} perguntas)")
    print(f"  {'k':>4}{'seletor LLM':>16}{'BM25':>14}")
    for k in (5, 10, 20, 30):
        print(f"  {k:>4}{cobertura(k):>15.0%}{cobertura_bm25(k):>14.0%}")
    print(f"\n  palavras cruas medias no top-10: "
          f"{statistics.mean(d['palavras_top10'] for d in por_pergunta.values()):.0f}"
          f"   no top-20: "
          f"{statistics.mean(d['palavras_top20'] for d in por_pergunta.values()):.0f}")

    destino = HERE / f"resultados_seletor_llm_{rotulo}.json"
    destino.write_text(json.dumps({
        "alvo": rotulo, "n": n, "modelo": MODELO,
        "defeitos": {"sem_linha_score": sem_linha, "bloqueadas": bloqueadas,
                     "finish_reason_nao_stop": cortadas, "sem_cache": faltando,
                     "chamadas": total_ch},
        "cobertura_llm": {str(k): cobertura(k) for k in (5, 10, 20, 30)},
        "cobertura_bm25": {str(k): cobertura_bm25(k) for k in (5, 10, 20, 30)},
        "palavras_top10": statistics.mean(
            d["palavras_top10"] for d in por_pergunta.values()),
        "palavras_top20": statistics.mean(
            d["palavras_top20"] for d in por_pergunta.values()),
        "por_pergunta": por_pergunta,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
