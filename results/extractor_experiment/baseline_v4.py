#!/usr/bin/env python3
"""Re-mede o pipeline v4+a1 congelado NESTE arnes — mesmo retriever, top-k,
matcher e conjunto que os arms do experimento.

Por que existe: os `36/53` do prediction.json foram escritos a mao em
2026-07-30 sem registrar retriever, top-k nem truncagem, e nenhum script do
repositorio os recalcula. Compara-los com um arm medido aqui confunde diferenca
de EXTRATOR com diferenca de ARNES — e foi exatamente o que aconteceu quando
publiquei "o 3-flash regride -4 contra o congelado" (retratado).

A escolha de desenho que torna isto uma comparacao e nao um confound: o MODELO
FICA CONSTANTE. Rodar o v4 no gemma e o prompt novo no Gemini mediria as duas
coisas de uma vez. Aqui os dois lados usam o MESMO modelo Vertex, entao a unica
variavel e' o desenho do extrator:

  v4+a1 congelado : triplas nuas + menu guiado + value_repair (reparo por
                    particionamento de string: corta oracao em virgula/
                    ponto-e-virgula/conjuncao, escolhe o pedaco com >=50% de
                    sobreposicao de tokens)
  extract_qwen    : um prompt so', object portador de valor + qualifiers,
                    aterrado por quote verbatim

E' a pergunta original — particionamento de string contra extracao por LLM —
com tudo o mais segurado.

Uso:
  P=/home/loterio/anaconda3/bin/python3
  $P results/extractor_experiment/baseline_v4.py --model=vertex:gemini-2.5-pro
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import render_scene, wants_assistant_facts  # noqa: E402
from scene_memory.scene.assembly import build_scene  # noqa: E402
from scene_memory.scene.session_facts import extract_session_facts  # noqa: E402

_VALIDOS = ("--model=", "--workers=", "--num-predict=")
for _a in sys.argv[1:]:
    if not _a.startswith(_VALIDOS):
        raise SystemExit(f"argumento nao reconhecido: {_a!r}")

MODEL = next((a.split("=", 1)[1] for a in sys.argv[1:]
              if a.startswith("--model=")), "vertex:gemini-2.5-pro")
WORKERS = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                    if a.startswith("--workers=")), "12"))
NUM_PREDICT = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                        if a.startswith("--num-predict=")), "32768"))
# Cache SEPARADO do pipeline de producao. Escrever em data/session_facts
# contaminaria as caches de eval existentes com extracoes de outro modelo, e
# elas sustentam numeros ja publicados.
CACHE = HERE / f"cache-v4frozen-{MODEL.replace(':', '_').replace('/', '_')}"


def main() -> None:
    if MODEL.startswith("vertex:"):
        import scene_memory.reader.vertex  # noqa: F401
    CACHE.mkdir(exist_ok=True)
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    alvo = set(json.loads((HERE / "prediction.json").read_text(
        encoding="utf-8"))["baseline_12_alvo"]["ids_que_perdem"])
    perguntas = sorted(i for i, e in exemplos.items()
                       if e.category == "single-session-assistant"
                       and wants_assistant_facts(e.query))
    retriever = make_retriever("bm25")           # o mesmo do run.py
    tops = {}
    for qid in perguntas:
        e = exemplos[qid]
        por_id = {u.id: u for u in e.units}
        tops[qid] = [por_id[r.unit_id] for r in retriever.retrieve(e.units, e.query, 5)]

    local = threading.local()

    def _cliente():
        if not hasattr(local, "c"):
            cli = set_token_budget(make_client(MODEL), NUM_PREDICT)
            cli.think = False        # mesma regua dos arms sem raciocinio
            local.c = cli
        return local.c

    def _uma(qid: str) -> dict:
        exemplo, top = exemplos[qid], tops[qid]
        cli = _cliente()
        fatos = extract_session_facts(top, cli, cache_key=qid, version="v4",
                                      passes=1, progress=False, cache_dir=CACHE)
        # a1: o fix dos fatos do assistente, parte do "congelado" que o
        # experimento usa como linha de base (REPORT.md chama de "v4+a1").
        if wants_assistant_facts(exemplo.query):
            assistente = extract_session_facts(top, cli, cache_key=qid,
                                               version="a1", passes=1,
                                               progress=False, cache_dir=CACHE)
            fatos = {u.id: list(fatos.get(u.id, [])) + list(assistente.get(u.id, []))
                     for u in top}
        cena = render_scene(build_scene(top, fatos))   # build_scene ja aplica value_repair
        return {"id": qid, "in_target_9": qid in alvo,
                "gold_survives_with_qualifiers": match(cena, str(exemplo.gold_answer)),
                "words": len(cena.split())}

    inicio = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        linhas = list(pool.map(_uma, perguntas))
    print(f"{len(linhas)} perguntas em {(time.time()-inicio)/60:.1f}min")

    saida = HERE / f"results-v4frozen-{MODEL.replace(':', '_').replace('/', '_')}.json"
    saida.write_text(json.dumps(linhas, indent=2), encoding="utf-8")

    def _g(rs):
        return sum(r["gold_survives_with_qualifiers"] for r in rs)
    nove = [r for r in linhas if r["in_target_9"]]
    resto = [r for r in linhas if not r["in_target_9"]]
    print(f"\nv4+a1 CONGELADO em {MODEL}")
    print(f"  todas               : {_g(linhas)}/{len(linhas)}")
    print(f"  9 alvo (enviesadas) : {_g(nove)}/{len(nove)}")
    print(f"  {len(resto)} restantes        : {_g(resto)}/{len(resto)}   <- o numero que vale")
    print(f"  palavras/cena       : {sum(r['words'] for r in linhas)/len(linhas):.0f}")
    print(f"escrito em {saida}")


if __name__ == "__main__":
    main()
