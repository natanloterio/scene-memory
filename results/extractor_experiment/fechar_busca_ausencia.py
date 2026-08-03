#!/usr/bin/env python3
"""Fecha o braco: campea, fragilidade e o teto do proprio metodo.

Tres coisas que faltavam depois da varredura:
  1. a variante H (token de conteudo isolado) com o filtro PRINCIPIADO de data
     e ordinal — e' o unico jeito de alcancar 'uncle' e 'undergrad';
  2. bootstrap do liquido da campea, porque +3 com 9 disparos e' fragil;
  3. o teto do metodo: em quantas das 10 do pote existe ALGUM termo que uma
     busca literal julgaria ausente, com extracao perfeita.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import (DIAS, GENERICAS, MESES, QUESTIONADORAS,  # noqa: E402
                            acervo_texto, extrai, normaliza, presente_janela)
from olhar_multissessao import carregar  # noqa: E402

SISTEMA = HERE / "resultados_sistema.json"
SAIDA = HERE / "resultados_busca_ausencia_fechamento.json"
FORA_DE_ROTA = {"recomendacao", "preferencia"}

# classe principiada, nao ajuste: data nunca e' entidade a conferir no acervo
ORDINAIS = {f"{n}{s}" for n in range(1, 32)
            for s in ("st", "nd", "rd", "th")} | {
    "first", "second", "third", "fourth", "fifth", "earliest", "latest"}


def campea(exemplo) -> list[str]:
    """nome proprio ou termo entre aspas, ausente numa janela de 8 palavras."""
    acervo = acervo_texto(exemplo.units, False)
    return [e.texto for e in extrai(exemplo.query, True, False)
            if e.tipo in {"aspas", "proprio"}
            and not presente_janela(e.texto, acervo, 8)]


def token_isolado(exemplo, filtrar_data: bool) -> list[str]:
    acervo = acervo_texto(exemplo.units, False)
    veto = GENERICAS | QUESTIONADORAS
    if filtrar_data:
        veto = veto | MESES | DIAS | ORDINAIS
    alvos = set()
    for e in extrai(exemplo.query, True, False):
        alvos.update(t for t in normaliza(e.texto).split()
                     if t not in veto and len(t) >= 3)
    fora = [t for t in sorted(alvos) if not presente_janela(t, acervo, 8)]
    fora += [e.texto for e in extrai(exemplo.query, True, False)
             if e.tipo in {"aspas", "proprio"} and e.n_tokens > 1
             and not presente_janela(e.texto, acervo, 8)]
    return sorted(set(fora))


def contabiliza(det, certo):
    ab = {q: q.endswith("_abs") for q in det}
    ganho = [q for q in det if ab[q] and not certo[q]]
    custo = [q for q in det if not ab[q] and certo[q]]
    em_abs = [q for q in det if ab[q]]
    return {"disparos": len(det), "em_abs": len(em_abs), "ganho": len(ganho),
            "custo": len(custo), "liquido": len(ganho) - len(custo),
            "precisao": round(len(em_abs) / len(det), 3) if det else None,
            "quais_ganho": sorted(ganho), "quais_custo": sorted(custo)}


def main() -> None:
    exemplos, _, _ = carregar()
    bruto = json.loads(SISTEMA.read_text(encoding="utf-8"))
    certo, rotas = bruto["certo"], bruto["rotas"]
    qids = [q for q in sorted(certo) if rotas.get(q) not in FORA_DE_ROTA]

    regras = {
        "campea (nome proprio ausente)": campea,
        "H token isolado, sem filtro": lambda e: token_isolado(e, False),
        "H token isolado, sem data/ordinal": lambda e: token_isolado(e, True),
    }
    saida = {}
    for nome, f in regras.items():
        det = {q: v for q in qids if (v := f(exemplos[q]))}
        saida[nome] = contabiliza(det, certo)
        saida[nome]["faltando"] = {q: det[q] for q in sorted(det)}
        r = saida[nome]
        print(f"{nome:<36} disp={r['disparos']:>3} em_abs={r['em_abs']:>3} "
              f"ganho={r['ganho']:>2} custo={r['custo']:>3} "
              f"liq={r['liquido']:>4} prec={r['precisao']}")

    # ---------------- bootstrap do liquido da campea, sobre as 422
    todos = sorted(certo)
    det = {q: v for q in qids if (v := campea(exemplos[q]))}
    delta = {}
    for q in todos:
        if q not in det:
            delta[q] = 0
        elif q.endswith("_abs"):
            delta[q] = 0 if certo[q] else 1
        else:
            delta[q] = -1 if certo[q] else 0
    vals = [delta[q] for q in todos]
    rnd = random.Random(20260803)
    n = len(vals)
    amostras = sorted(sum(rnd.choices(vals, k=n)) for _ in range(10000))
    ci = (amostras[500], amostras[9500])
    print(f"\nliquido observado: {sum(vals):+d}   "
          f"bootstrap CI90: [{ci[0]:+d}, {ci[1]:+d}]   "
          f"P(liquido<=0) = {sum(1 for a in amostras if a <= 0) / 100:.1f}%")
    saida["bootstrap_campea"] = {
        "liquido": sum(vals), "ci90": list(ci),
        "p_nao_positivo": sum(1 for a in amostras if a <= 0) / 10000}

    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                     encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
