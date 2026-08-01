#!/usr/bin/env python3
"""Os 12 casos onde k=10 e k=20 DISCORDAM — a uniao de 78 e' selecionavel?

A varredura (d30d723) deixou dois pontos de operacao empatados em 72/133 e uma
uniao de 78. Antes de desenhar qualquer seletor: os 12 casos de discordancia
sao evidencia que so' um dos lados TEM, ou sao a mesma evidencia lida de dois
jeitos?

A pergunta tem resposta estrutural. O bm25 top-10 e' subconjunto do top-20, e o
corte de 2000 palavras so' remove linhas. Entao

    memoria(k=10, 2000)  SUBSET  memoria(k=20, sem corte)

sempre. Os 6 casos que so' o k=10 acerta sao, por construcao, casos em que
MENOS informacao ganhou: distracao pura. Os 6 do k=20 sao evidencia que o
top-10 nao alcancava. Sao dois defeitos diferentes e so' um deles tem cara de
selecionavel.

ZERO chamadas de API: le o cache do leitor e do corretor que a varredura
encheu. Se faltar entrada, o caso e' reportado como `sem cache` e nao medido.

Uso: /home/loterio/anaconda3/bin/python3 .../abrir_uniao.py [n_detalhes]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from varredura_k import linhas_de  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
import importlib  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402

CATEGORIA = "multi-session"
A_ROTULO, B_ROTULO = "k=10|2000", "k=20|sem corte"
RESULTADOS = HERE / "resultados_varredura_k.json"


def _cacheado(pasta: Path, cliente, system: str, user: str) -> str | None:
    """A resposta guardada, ou None. NUNCA chama o modelo."""
    caminho = L._cache(pasta, cliente, system, user)
    if not caminho.exists():
        return None
    return json.loads(caminho.read_text(encoding="utf-8"))["texto"]


def resposta_cacheada(memoria: str, pergunta: str, cliente) -> str | None:
    return _cacheado(L.CACHE_RESPOSTA, cliente, L.SYSTEM_LEITOR,
                     f"Facts:\n{memoria}\n\nQuestion: {pergunta}\nAnswer:")


def main() -> None:
    limite = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    exemplos, notas, cru = carregar()
    varredura = json.loads(RESULTADOS.read_text(encoding="utf-8"))
    pa = varredura[f"{CATEGORIA}|{A_ROTULO}"]["por_pergunta"]
    pb = varredura[f"{CATEGORIA}|{B_ROTULO}"]["por_pergunta"]
    ids = sorted(set(pa) & set(pb))

    cli_extrator = cliente_de("vertex:gemini-3-flash-preview", 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    cli_leitor = L.cliente_leitor()

    linha_de_caso = {}
    for qid in ids:
        ex = exemplos[qid]
        l10 = linhas_de(ex, 10, cli_extrator, mod, diretorio)
        l20 = linhas_de(ex, 20, cli_extrator, mod, diretorio)
        if l10 is None or l20 is None:
            continue
        mem_a = C.selecionar(l10, str(ex.query), 2000)
        mem_b = "\n".join(l20)
        gold = str(ex.gold_answer)
        linha_de_caso[qid] = {
            "certo_a": pa[qid], "certo_b": pb[qid],
            "ouro_em_a": match(mem_a, gold), "ouro_em_b": match(mem_b, gold),
            "pal_a": len(mem_a.split()), "pal_b": len(mem_b.split()),
            "resp_a": resposta_cacheada(mem_a, str(ex.query), cli_leitor),
            "resp_b": resposta_cacheada(mem_b, str(ex.query), cli_leitor),
            "abs": qid.endswith("_abs"),
        }

    print(f"{len(linha_de_caso)} de {len(ids)} perguntas reconstruidas do cache\n")

    # 1. o ouro sobrevive na memoria? — write-side, cego ao leitor
    print("EVIDENCIA NA MEMORIA (ouro sobrevive ao render), so' respondiveis")
    resp = [c for q, c in linha_de_caso.items() if not c["abs"]]
    print("  k=10/2000: %d/%d   k=20/sem corte: %d/%d"
          % (sum(c["ouro_em_a"] for c in resp), len(resp),
             sum(c["ouro_em_b"] for c in resp), len(resp)))
    so_b = [c for c in resp if c["ouro_em_b"] and not c["ouro_em_a"]]
    so_a = [c for c in resp if c["ouro_em_a"] and not c["ouro_em_b"]]
    print("  so' em B (o top-20 trouxe): %d   so' em A (o corte de 2000 nao "
          "tirou, impossivel): %d" % (len(so_b), len(so_a)))

    # 2. acerto condicionado a presenca da evidencia
    print("\nACERTO DADO QUE A EVIDENCIA ESTA NA MEMORIA (respondiveis)")
    for rot, chave_ouro, chave_certo in ((A_ROTULO, "ouro_em_a", "certo_a"),
                                         (B_ROTULO, "ouro_em_b", "certo_b")):
        com = [c for c in resp if c[chave_ouro]]
        sem = [c for c in resp if not c[chave_ouro]]
        print("  %-14s com evidencia %3d/%3d = %3.0f%%   sem evidencia %3d/%3d = %3.0f%%"
              % (rot, sum(c[chave_certo] for c in com), len(com),
                 100 * sum(c[chave_certo] for c in com) / max(len(com), 1),
                 sum(c[chave_certo] for c in sem), len(sem),
                 100 * sum(c[chave_certo] for c in sem) / max(len(sem), 1)))

    # 3. os discordantes
    disc = [(q, c) for q, c in linha_de_caso.items() if c["certo_a"] != c["certo_b"]]
    so_a_ids = [q for q, c in disc if c["certo_a"]]
    so_b_ids = [q for q, c in disc if c["certo_b"]]
    print(f"\nDISCORDANCIA: {len(so_a_ids)} so' A, {len(so_b_ids)} so' B")
    print("  dos %d que so' A acerta, %d sao _abs (pergunta sem resposta)"
          % (len(so_a_ids), sum(q.endswith("_abs") for q in so_a_ids)))
    print("  dos %d que so' B acerta, %d tem o ouro na memoria de A tambem"
          % (len(so_b_ids),
             sum(linha_de_caso[q]["ouro_em_a"] for q in so_b_ids)))
    print("  dos %d que so' A acerta, %d tem o ouro na memoria de B tambem "
          "(= distracao, a evidencia estava la')"
          % (len(so_a_ids),
             sum(linha_de_caso[q]["ouro_em_b"] for q in so_a_ids)))

    print("\n" + "=" * 78)
    for qid, c in disc[:limite]:
        ex = exemplos[qid]
        vence = "A (k=10)" if c["certo_a"] else "B (k=20)"
        print(f"\n### {qid}   vence: {vence}"
              f"{'   [PERGUNTA SEM RESPOSTA]' if c['abs'] else ''}")
        print(f"P: {str(ex.query)[:300]}")
        print(f"OURO: {str(ex.gold_answer)[:300]}")
        print(f"  A  {c['pal_a']:>5} pal  ouro na memoria: {c['ouro_em_a']}"
              f"  ->  {str(c['resp_a'])[:220]!r}")
        print(f"  B  {c['pal_b']:>5} pal  ouro na memoria: {c['ouro_em_b']}"
              f"  ->  {str(c['resp_b'])[:220]!r}")


if __name__ == "__main__":
    main()
