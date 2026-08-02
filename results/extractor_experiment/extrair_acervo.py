#!/usr/bin/env python3
"""Enche o cache com TODAS as sessoes das perguntas onde a busca falha.

Mesmo cache, mesma impressao digital, mesmo extrator (uniao v1+v5) do resto da
bancada — muda so' QUAIS unidades entram: nao o top-k, todas.

So' ESCREVE CACHE. A medicao e' de `sonda_acervo.py`, que le o mesmo cache e
nao gasta chamada de extracao. Separado de proposito: a extracao demora e a
medicao nao, e misturar as duas ja' custou uma execucao inteira aqui.

Retoma de onde parou — arquivo que existe nao e' reextraido.

Uso: /home/loterio/anaconda3/bin/python3 .../extrair_acervo.py [--workers=48]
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

from alvos_acervo import carregar_tudo, descobertas  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402

import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
NUM_PREDICT = 32768
UNIT_CHARS = 24000


def main() -> None:
    trabalhadores = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                              if a.startswith("--workers=")), "48"))
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    modelo_cli = cliente_de(MODELO, NUM_PREDICT, False)   # so' para a chave

    exemplos, bruto = carregar_tudo()
    alvos, _ = descobertas(exemplos, bruto)

    pendentes, ja_tem = [], 0
    for qid in alvos:
        for unidade in exemplos[qid].units:
            if caminho(diretorio, qid, unidade, modelo_cli,
                       mod.SYSTEM, mod.build_user).exists():
                ja_tem += 1
            else:
                pendentes.append((qid, unidade))

    total_un = ja_tem + len(pendentes)
    print(f"{len(alvos)} perguntas x TODAS as sessoes = {total_un} unidades "
          f"({total_un/max(len(alvos),1):.0f} por pergunta)")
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
            if total % 200 == 0:
                minutos = (time.time() - inicio) / 60
                resta = (len(pendentes) - total) / max(total / max(minutos, 1e-9), 1e-9)
                print(f"  {total}/{len(pendentes)}  {total/max(minutos,1e-9):.0f} un/min"
                      f"  faltam ~{resta:.0f} min", flush=True)

    minutos = (time.time() - inicio) / 60
    print(f"\nextraidas {feitos}, falhas {falhas}, em {minutos:.0f} min "
          f"({feitos/max(minutos,1e-9):.0f} un/min)")

    # O GUARDIAO. Unidade truncada invalida o braco ate' descobrir o que cortou.
    cortadas = 0
    for qid in alvos:
        for unidade in exemplos[qid].units:
            alvo = caminho(diretorio, qid, unidade, modelo_cli,
                           mod.SYSTEM, mod.build_user)
            if not alvo.exists():
                continue
            d = json.loads(alvo.read_text(encoding="utf-8"))
            if d.get("truncated_autoritativo") or d.get("truncated"):
                cortadas += 1
    if cortadas:
        print(f"UNIDADES TRUNCADAS: {cortadas} de {total_un} "
              f"({cortadas/total_un:.2%}) <- descubra o que cortou antes de ler")


if __name__ == "__main__":
    main()
