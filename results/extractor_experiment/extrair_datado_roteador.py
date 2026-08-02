#!/usr/bin/env python3
"""Enche o cache do extrator DATADO nas perguntas que o ROTEADOR manda para a
rota temporal e que `extrair_datado.py` nao cobriu.

`extrair_datado.py` extraiu as duas categorias fracas (multi-sessao e temporal),
266 perguntas. O roteador decide por FORMA e nao por categoria, entao ele manda
para a rota temporal um punhado de perguntas de single-session — que nao tem
cache. Sem elas, a rota temporal ficaria com buraco e as perguntas sairiam da
conta, o que enviesaria a comparacao para o lado do roteador.

So' ESCREVE CACHE, no MESMO diretorio e pela MESMA `caminho_datado`. Nao ha' uma
segunda definicao do texto enviado.

GUARDA: truncagem contada e impressa. Se `cortadas > 0` o resultado nao vale.

Uso: /home/loterio/anaconda3/bin/python3 .../extrair_datado_roteador.py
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
from extrair_datado import CACHE, MODELO, NUM_PREDICT, UNIT_CHARS  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from roteador import K_TEMPORAL, rota  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401


def main() -> None:
    CACHE.mkdir(exist_ok=True)
    exemplos, _, cru = carregar()
    modelo_cli = cliente_de(MODELO, NUM_PREDICT, False)
    retriever = make_retriever("bm25")

    alvos = [q for q in sorted(exemplos)
             if rota(str(exemplos[q].query)) == "temporal"]
    pendentes, ja_tem, sem_data = [], 0, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        datas = cru[qid].get("haystack_dates") or []
        if len(datas) != len(exemplo.units):
            sem_data += 1
            continue
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, K_TEMPORAL)]
        for unidade in top:
            dia = datas[unidade.ts].split(" (")[0].replace("/", "-")
            if MOD.caminho_datado(CACHE, qid, unidade, modelo_cli, dia).exists():
                ja_tem += 1
            else:
                pendentes.append((qid, unidade, dia))

    faltosas = sorted({q for q, _, _ in pendentes})
    print(f"rota temporal: {len(alvos)} perguntas x top-{K_TEMPORAL}")
    print(f"  ja' em cache: {ja_tem}   a extrair: {len(pendentes)} unidades "
          f"em {len(faltosas)} perguntas")
    for qid in faltosas:
        print(f"    {qid} [{exemplos[qid].category}] {str(exemplos[qid].query)[:70]}")
    if sem_data:
        print(f"  {sem_data} perguntas sem datas alinhadas, fora")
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
        except Exception as err:                                  # noqa: BLE001
            if type(err).__name__ != "ConteudoBloqueado":
                raise
            fatos, rejeitados, cortado, datados = [], [], False, 0
            bloqueio = getattr(err, "motivo", "?")
        alvo.write_text(json.dumps({
            "facts": [{**f.__dict__, "qualifiers": [list(q) for q in f.qualifiers]}
                      for f in fatos],
            "rejected": [[item_, motivo] for item_, motivo in rejeitados],
            "truncated": cortado,
            "bloqueado": bloqueio,
            "finish_reason": getattr(cli, "last_finish_reason", None),
            "data_da_conversa": dia,
            "usage": dict(getattr(cli, "last_usage", {}) or {}),
        }, ensure_ascii=False), encoding="utf-8")
        return (1, len(fatos), datados, 1 if cortado else 0)

    inicio = time.time()
    feitos = fatos_tot = datados_tot = cortadas = falhas = 0
    with ThreadPoolExecutor(24) as pool:
        for futuro in as_completed([pool.submit(_extrai, i) for i in pendentes]):
            try:
                f, nf, nd, ct = futuro.result()
                feitos += f
                fatos_tot += nf
                datados_tot += nd
                cortadas += ct
            except Exception as err:                              # noqa: BLE001
                falhas += 1
                print(f"  FALHA {type(err).__name__}: {err}", flush=True)

    print(f"\nextraidas {feitos}, falhas {falhas}, em "
          f"{(time.time() - inicio) / 60:.1f} min")
    print(f"fatos: {fatos_tot}   com `when`: {datados_tot} = "
          f"{datados_tot / max(fatos_tot, 1):.0%}")
    print(f"UNIDADES TRUNCADAS: {cortadas}"
          + ("  <-- o resultado NAO vale, descubra o que cortou" if cortadas else ""))


if __name__ == "__main__":
    main()
