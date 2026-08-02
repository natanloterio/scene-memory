#!/usr/bin/env python3
"""As TRES reguas nos MESMOS pares, sem chamada nova.

`recorrigir.py` compara cada braco contra o booleano PUBLICADO nele, e isso
deixou de ser uma regua so': os bracos anteriores a 2026-08-02 foram publicados
com a V1 e os que a exploracao de arquiteturas produziu ja' nasceram com a V2.
Somar os dois num "antes" e' misturar reguas — e o proprio relatorio da
exploracao teve de separar `MESMA_REGUA_V2` de `regua_misturada_NAO_citar`.

Aqui o corte e' outro: um par (pergunta, resposta) so' entra se as TRES notas
estiverem em cache. Zero chamada, e a comparacao e' entre reguas no mesmo dado.

Uso: /home/loterio/anaconda3/bin/python3 .../tres_reguas.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from coletar_bracos import bracos  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402

REGUAS = {"V1": L.SYSTEM_CORRETOR_V1, "V2": L.SYSTEM_CORRETOR_V2,
          "V3": L.SYSTEM_CORRETOR}


def nota_em_cache(cliente, system: str, pergunta: str, gold: str, resposta: str):
    """A nota se ela ja' foi paga, senao None. NUNCA chama o modelo."""
    caminho = L._cache(L.CACHE_NOTA, cliente, system,
                       L.user_corretor(pergunta, gold, resposta))
    if not caminho.exists():
        return None
    return L.nota_de(json.loads(caminho.read_text(encoding="utf-8"))["texto"])


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cli = L.cliente_leitor()

    pares = sorted({(q, r) for b in bracos() for q, r in b["respostas"].items()})
    tabela = collections.defaultdict(lambda: collections.Counter())
    faltando = collections.Counter()
    completos = 0
    for qid, resposta in pares:
        ex = exemplos[qid]
        notas = {v: nota_em_cache(cli, s, str(ex.query), str(ex.gold_answer), resposta)
                 for v, s in REGUAS.items()}
        for v, n in notas.items():
            if n is None:
                faltando[v] += 1
        if any(n is None for n in notas.values()):
            continue
        completos += 1
        cat = ex.category
        tabela[cat]["n"] += 1
        for v, n in notas.items():
            tabela[cat][v] += bool(n)
        tabela[cat]["matcher"] += bool(match(resposta, str(ex.gold_answer)))
        # as duas direcoes, sempre separadas
        if notas["V3"] and not notas["V1"]:
            tabela[cat]["V1->V3 F para V"] += 1
        if notas["V1"] and not notas["V3"]:
            tabela[cat]["V1->V3 V para F"] += 1

    print(f"{len(pares)} pares unicos; {completos} com as TRES notas em cache")
    if faltando:
        print(f"  sem cache por regua: {dict(faltando)} — fora da conta, "
              f"nao estimados")
    print(f"\n  {'categoria':<28}{'n':>6}{'V1':>8}{'V2':>8}{'V3':>8}"
          f"{'matcher':>10}{'F->V':>7}{'V->F':>7}")
    total = collections.Counter()
    for cat in sorted(tabela, key=lambda c: -tabela[c]["n"]):
        t = tabela[cat]
        total.update(t)
        n = t["n"]
        print(f"  {cat:<28}{n:>6}{t['V1']/n:>8.1%}{t['V2']/n:>8.1%}"
              f"{t['V3']/n:>8.1%}{t['matcher']/n:>10.1%}"
              f"{t['V1->V3 F para V']:>7}{t['V1->V3 V para F']:>7}")
    n = total["n"]
    print(f"  {'TOTAL':<28}{n:>6}{total['V1']/n:>8.1%}{total['V2']/n:>8.1%}"
          f"{total['V3']/n:>8.1%}{total['matcher']/n:>10.1%}"
          f"{total['V1->V3 F para V']:>7}{total['V1->V3 V para F']:>7}")

    print(f"\n  as barras da V3 (previsao_corretor_v3.json, commitada antes):")
    ms = tabela["multi-session"]
    b1 = ms["V1->V3 F para V"] >= 50 and ms["V1->V3 V para F"] <= 2
    print(f"  B1 conserto da contagem sobrevive   "
          f"{ms['V1->V3 F para V']} F->V, {ms['V1->V3 V para F']} V->F   "
          f"(pedia >=50 e <=2)  {'PASSA' if b1 else 'FALHA'}")
    pref = tabela["single-session-preference"]
    taxa = pref["V3"] / max(pref["n"], 1)
    b3 = 0.22 <= taxa <= 0.30
    print(f"  B3 a licenca fechou                 preferencia V3 = {taxa:.1%}"
          f"   (V1 {pref['V1']/max(pref['n'],1):.1%}, "
          f"V2 {pref['V2']/max(pref['n'],1):.1%}; pedia 22%-30%)  "
          f"{'PASSA' if b3 else 'FALHA'}")
    for cat in ("single-session-user", "single-session-assistant"):
        t = tabela[cat]
        d = (t["V3"] - t["V1"]) / max(t["n"], 1)
        print(f"  B4 {cat:<32} V3-V1 = {d:+.1%}   "
              f"(pedia <=2 pts)  {'PASSA' if abs(d) <= 0.02 else 'FALHA'}")

    destino = HERE / "resultados_tres_reguas.json"
    destino.write_text(json.dumps(
        {"pares": len(pares), "completos": completos,
         "sem_cache_por_regua": dict(faltando),
         "por_categoria": {c: dict(t) for c, t in tabela.items()}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
