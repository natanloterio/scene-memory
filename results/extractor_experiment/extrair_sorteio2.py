#!/usr/bin/env python3
"""O MESMO prompt antigo, um SEGUNDO sorteio — a faixa de ruido do extrator.

Medido em 4 unidades antes de escrever isto: o mesmo pedido, rodado duas vezes,
devolve conjuntos de fatos com 11%, 15%, 57% e 71% de sobreposicao, e nenhuma
das quatro unidades repetiu o conjunto. O extrator NAO e' deterministico.

Isso e' inofensivo enquanto controle e tratamento LEEM O MESMO CACHE, que era o
caso de todos os bracos ate 205322e. Deixa de ser no momento em que um braco
re-extrai: a diferenca entre "memoria antiga" e "memoria datada" passa a conter
o sorteio, e alguns pontos de diferenca ficam ilegiveis.

Este script produz o controle que torna aquilo legivel. Prompt identico,
diretorio de cache diferente — a chave e a mesma impressao digital, entao um
diretorio novo E' o que forca uma chamada nova. A distancia read-side entre o
sorteio 1 e o sorteio 2 e' a faixa de ruido; so' acima dela o efeito da data
afirma alguma coisa.

Uso: .../extrair_sorteio2.py [--k=10] [--workers=48]
"""
from __future__ import annotations

import importlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from cache_paths import caminho, cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
NUM_PREDICT = 32768
UNIT_CHARS = 24000
CATEGORIAS = ("multi-session", "temporal-reasoning")
CACHE = HERE / "cache-extract_uniao-sorteio2-vertex_gemini-3-flash-preview"


def _arg(nome: str, default):
    for a in sys.argv[1:]:
        if a.startswith(f"--{nome}="):
            return a.split("=", 1)[1]
    return default


def main() -> None:
    k = int(_arg("k", 10))
    trabalhadores = int(_arg("workers", 48))

    CACHE.mkdir(exist_ok=True)
    exemplos, notas, _ = carregar()
    mod = importlib.import_module("extract_uniao")
    modelo_cli = cliente_de(MODELO, NUM_PREDICT, False)
    retriever = make_retriever("bm25")

    alvos = [q for q, n in notas.items() if n["categoria"] in CATEGORIAS]
    pendentes, ja_tem = [], 0
    for qid in alvos:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        for hit in retriever.retrieve(exemplo.units, exemplo.query, k):
            unidade = por_id[hit.unit_id]
            if caminho(CACHE, qid, unidade, modelo_cli,
                       mod.SYSTEM, mod.build_user).exists():
                ja_tem += 1
            else:
                pendentes.append((qid, unidade))

    print(f"{len(alvos)} perguntas x top-{k} = {ja_tem + len(pendentes)} unidades")
    print(f"ja' em cache: {ja_tem}   a extrair: {len(pendentes)}", flush=True)
    if not pendentes:
        return

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_de(MODELO, NUM_PREDICT, False)
        return local.c

    def _extrai(item):
        qid, unidade = item
        cli = _cli()
        alvo = caminho(CACHE, qid, unidade, cli, mod.SYSTEM, mod.build_user)
        if alvo.exists():
            return (0, 0, 0)
        try:
            fatos, rejeitados, cortado = mod.extract_unit(unidade.text[:UNIT_CHARS], cli)
            bloqueio = None
        except Exception as err:
            if type(err).__name__ != "ConteudoBloqueado":
                raise
            fatos, rejeitados, cortado = [], [], False
            bloqueio = getattr(err, "motivo", "?")
        alvo.write_text(json.dumps({
            "facts": [{**f.__dict__, "qualifiers": [list(q) for q in f.qualifiers]}
                      for f in fatos],
            "rejected": [[item_, motivo] for item_, motivo in rejeitados],
            "truncated": cortado,
            "bloqueado": bloqueio,
            "finish_reason": getattr(cli, "last_finish_reason", None),
            "usage": dict(getattr(cli, "last_usage", {}) or {}),
        }, ensure_ascii=False), encoding="utf-8")
        return (1, len(fatos), 1 if cortado else 0)

    inicio = time.time()
    feitos = fatos_tot = cortadas = falhas = 0
    with ThreadPoolExecutor(trabalhadores) as pool:
        futuros = [pool.submit(_extrai, item) for item in pendentes]
        for futuro in as_completed(futuros):
            try:
                f, nf, ct = futuro.result()
                feitos += f
                fatos_tot += nf
                cortadas += ct
            except Exception as err:                      # noqa: BLE001
                falhas += 1
                if falhas <= 5:
                    print(f"  FALHA {type(err).__name__}: {err}", flush=True)
            total = feitos + falhas
            if total % 200 == 0:
                minutos = (time.time() - inicio) / 60
                resta = (len(pendentes) - total) / max(total / max(minutos, 1e-9), 1e-9)
                print(f"  {total}/{len(pendentes)}  {total/max(minutos,1e-9):.0f} un/min"
                      f"  faltam ~{resta:.0f} min", flush=True)

    minutos = (time.time() - inicio) / 60
    print(f"\nextraidas {feitos}, falhas {falhas}, em {minutos:.0f} min")
    print(f"fatos: {fatos_tot} ({fatos_tot/max(feitos,1):.1f} por unidade)")
    print(f"UNIDADES TRUNCADAS: {cortadas}"
          + ("  <-- o resultado NAO vale" if cortadas else ""))


if __name__ == "__main__":
    main()
