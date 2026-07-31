#!/usr/bin/env python3
"""Enche o cache de extracao com o top-K das perguntas de uma categoria.

Por que K maior. Medido em `recall_k.py`: as sessoes de evidencia entram TODAS
no top-5 em 64% das multi-sessao e 74% das temporais, contra 99-100% nas de
sessao unica. E ter a evidencia inteira e' o que separa acerto de erro —
cruzando as duas causas, 63% de acerto com cobertura completa contra 10% sem.

  cobertura completa   k=5   k=10  k=20  k=30
  multi-session        64%    80%   88%   95%
  temporal-reasoning   74%    84%   94%   95%

Este script so' ESCREVE CACHE. A medicao e' de `varredura_k.py`, que le o mesmo
cache e nao gasta chamada nenhuma de extracao. Separado de proposito: a extracao
demora horas e a medicao segundos, e misturar as duas ja' custou uma execucao
inteira nesta bancada.

Retoma de onde parou — arquivo que existe nao e' reextraido.

Uso: .../extrair_topk.py --k=20 --workers=48 [--categorias=multi-session,...]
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

from scene_memory import datasets  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
NUM_PREDICT = 32768
UNIT_CHARS = 24000
FRACAS = ("multi-session", "temporal-reasoning")


def _arg(nome: str, default):
    for a in sys.argv[1:]:
        if a.startswith(f"--{nome}="):
            return a.split("=", 1)[1]
    return default


def main() -> None:
    k = int(_arg("k", 20))
    trabalhadores = int(_arg("workers", 48))
    categorias = tuple(_arg("categorias", ",".join(FRACAS)).split(","))

    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    modelo_cli = cliente_de(MODELO, NUM_PREDICT, False)   # so' para a impressao digital

    exemplos = [e for e in datasets.load("lme_heldout_s") if e.category in categorias]
    retriever = make_retriever("bm25")

    pendentes: list[tuple[str, object]] = []
    ja_tem = 0
    for exemplo in exemplos:
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, k)]
        for unidade in top:
            if caminho(diretorio, exemplo.id, unidade, modelo_cli,
                       mod.SYSTEM, mod.build_user).exists():
                ja_tem += 1
            else:
                pendentes.append((exemplo.id, unidade))

    print(f"categorias: {', '.join(categorias)}")
    print(f"{len(exemplos)} perguntas x top-{k} = {ja_tem + len(pendentes)} unidades")
    print(f"ja' em cache: {ja_tem}   a extrair: {len(pendentes)}", flush=True)
    if not pendentes:
        return

    local = threading.local()

    def _cli():
        # um cliente por thread: compartilhar um so' serializa o `last_usage` e
        # o `last_finish_reason`, que sao estado de instancia
        if not hasattr(local, "c"):
            local.c = cliente_de(MODELO, NUM_PREDICT, False)
        return local.c

    def _extrai(item):
        qid, unidade = item
        cli = _cli()
        alvo = caminho(diretorio, qid, unidade, cli, mod.SYSTEM, mod.build_user)
        if alvo.exists():
            return 0
        try:
            fatos, rejeitados, cortado = mod.extract_unit(unidade.text[:UNIT_CHARS], cli)
            bloqueio = None
        except Exception as err:
            if type(err).__name__ != "ConteudoBloqueado":
                raise
            fatos, rejeitados, cortado = [], [], False
            bloqueio = getattr(err, "motivo", "?")
        finish = getattr(cli, "last_finish_reason", None)
        alvo.write_text(json.dumps({
            "facts": [{**f.__dict__, "qualifiers": [list(q) for q in f.qualifiers]}
                      for f in fatos],
            "rejected": [[item_, motivo] for item_, motivo in rejeitados],
            "truncated": cortado,
            "bloqueado": bloqueio,
            "finish_reason": finish,
            "truncated_autoritativo": None if finish is None else finish == "MAX_TOKENS",
            "usage": dict(getattr(cli, "last_usage", {}) or {}),
        }, ensure_ascii=False), encoding="utf-8")
        return 1

    inicio = time.time()
    feitos = falhas = 0
    with ThreadPoolExecutor(trabalhadores) as pool:
        futuros = [pool.submit(_extrai, item) for item in pendentes]
        for futuro in as_completed(futuros):
            try:
                feitos += futuro.result()
            except Exception as err:                      # noqa: BLE001
                falhas += 1
                if falhas <= 5:
                    print(f"  FALHA {type(err).__name__}: {err}", flush=True)
            total = feitos + falhas
            if total % 100 == 0:
                minutos = (time.time() - inicio) / 60
                resta = (len(pendentes) - total) / max(total / max(minutos, 1e-9), 1e-9)
                print(f"  {total}/{len(pendentes)}  {total/max(minutos,1e-9):.0f} un/min"
                      f"  faltam ~{resta:.0f} min", flush=True)

    minutos = (time.time() - inicio) / 60
    print(f"\nextraidas {feitos}, falhas {falhas}, em {minutos:.0f} min "
          f"({feitos/max(minutos,1e-9):.0f} un/min)")
    from scene_memory.reader.vertex import _RETRIES
    print(f"retentativas: {dict(_RETRIES)}")


if __name__ == "__main__":
    main()
