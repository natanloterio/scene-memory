#!/usr/bin/env python3
"""Enche o cache do extrator DATADO com o top-K das duas categorias fracas.

So' ESCREVE CACHE, como `extrair_topk.py`. A medicao e' de
`sonda_extrator_datado.py`, que le o mesmo cache e nao gasta chamada de
extracao. Separado de proposito: a extracao demora ~25 min e a medicao segundos,
e misturar as duas ja' custou uma execucao inteira nesta bancada.

Retoma de onde parou — arquivo que existe nao e' reextraido.

GUARDA: a truncagem e' contada e impressa no fim. Se `cortadas > 0` o resultado
nao vale e o conserto e' descobrir o que cortou, nao relaxar o guarda.

Uso: .../extrair_datado.py [--k=10] [--workers=48] [--limite=N]
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import extract_datado as MOD  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
NUM_PREDICT = 32768
UNIT_CHARS = 24000
CATEGORIAS = ("multi-session", "temporal-reasoning")
CACHE = HERE / "cache-extract_datado-vertex_gemini-3-flash-preview"


def _arg(nome: str, default):
    for a in sys.argv[1:]:
        if a.startswith(f"--{nome}="):
            return a.split("=", 1)[1]
    return default


def main() -> None:
    k = int(_arg("k", 10))
    trabalhadores = int(_arg("workers", 48))
    limite = int(_arg("limite", 0))

    CACHE.mkdir(exist_ok=True)
    exemplos, notas, cru = carregar()
    modelo_cli = cliente_de(MODELO, NUM_PREDICT, False)
    retriever = make_retriever("bm25")

    alvos = [q for q, n in notas.items() if n["categoria"] in CATEGORIAS]
    if limite:
        alvos = alvos[:limite]

    pendentes, ja_tem, sem_data = [], 0, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        datas = cru[qid].get("haystack_dates") or []
        if len(datas) != len(exemplo.units):
            sem_data += 1
            continue
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, k)]
        for unidade in top:
            dia = datas[unidade.ts].split(" (")[0].replace("/", "-")
            if MOD.caminho_datado(CACHE, qid, unidade, modelo_cli, dia).exists():
                ja_tem += 1
            else:
                pendentes.append((qid, unidade, dia))

    print(f"{len(alvos)} perguntas x top-{k} = {ja_tem + len(pendentes)} unidades")
    if sem_data:
        print(f"  {sem_data} perguntas sem datas alinhadas, fora")
    print(f"ja' em cache: {ja_tem}   a extrair: {len(pendentes)}", flush=True)
    if not pendentes:
        return

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_de(MODELO, NUM_PREDICT, False)
        return local.c

    def _extrai(item):
        qid, unidade, dia = item
        cli = _cli()
        alvo = MOD.caminho_datado(CACHE, qid, unidade, cli, dia)
        if alvo.exists():
            return (0, 0, 0, 0)
        try:
            fatos, rejeitados, cortado, datados = MOD.extract_unit(
                unidade.text[:UNIT_CHARS], dia, cli)
            bloqueio = None
        except Exception as err:
            if type(err).__name__ != "ConteudoBloqueado":
                raise
            fatos, rejeitados, cortado, datados = [], [], False, 0
            bloqueio = getattr(err, "motivo", "?")
        finish = getattr(cli, "last_finish_reason", None)
        alvo.write_text(json.dumps({
            "facts": [{**f.__dict__, "qualifiers": [list(q) for q in f.qualifiers]}
                      for f in fatos],
            "rejected": [[item_, motivo] for item_, motivo in rejeitados],
            "truncated": cortado,
            "bloqueado": bloqueio,
            "finish_reason": finish,
            "data_da_conversa": dia,
            "usage": dict(getattr(cli, "last_usage", {}) or {}),
        }, ensure_ascii=False), encoding="utf-8")
        return (1, len(fatos), datados, 1 if cortado else 0)

    inicio = time.time()
    feitos = fatos_tot = datados_tot = cortadas = falhas = 0
    with ThreadPoolExecutor(trabalhadores) as pool:
        futuros = [pool.submit(_extrai, item) for item in pendentes]
        for futuro in as_completed(futuros):
            try:
                f, nf, nd, ct = futuro.result()
                feitos += f
                fatos_tot += nf
                datados_tot += nd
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
                      f"  faltam ~{resta:.0f} min  |  fatos com `when`: "
                      f"{datados_tot}/{fatos_tot} = "
                      f"{datados_tot/max(fatos_tot,1):.0%}", flush=True)

    minutos = (time.time() - inicio) / 60
    print(f"\nextraidas {feitos}, falhas {falhas}, em {minutos:.0f} min "
          f"({feitos/max(minutos,1e-9):.0f} un/min)")
    print(f"fatos: {fatos_tot}   com `when`: {datados_tot} = "
          f"{datados_tot/max(fatos_tot,1):.0%}")
    print(f"UNIDADES TRUNCADAS: {cortadas}"
          + ("  <-- o resultado NAO vale, descubra o que cortou" if cortadas else ""))
    from scene_memory.reader.vertex import _RETRIES
    print(f"retentativas: {dict(_RETRIES)}")


if __name__ == "__main__":
    main()
