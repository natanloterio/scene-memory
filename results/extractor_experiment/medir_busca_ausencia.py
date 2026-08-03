#!/usr/bin/env python3
"""Mede a regra "recuse se alguma entidade da pergunta nao aparece no acervo".

Contabilidade declarada em previsao_busca_ausencia.json, escrita antes:
  ganho = das 10 _abs hoje ERRADAS, em quantas a regra dispara
  custo = das nao-_abs hoje CERTAS, em quantas a regra dispara
  liquido = ganho - custo

Zero chamadas a modelo. Uso:
  /home/loterio/anaconda3/bin/python3 medir_busca_ausencia.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import (Entidade, extrai, normaliza,  # noqa: E402
                            presente, presente_por_token)
from olhar_multissessao import carregar  # noqa: E402

SISTEMA = HERE / "resultados_sistema.json"
SAIDA = HERE / "resultados_busca_ausencia.json"


# ---------------------------------------------------------------- variantes

# (nome, usar_sintagma, so_apos_determinante, tipos, min_tokens, modo)
VARIANTES = [
    ("A proprios+aspas, literal",      False, False, {"aspas", "proprio"}, 1, "estrito"),
    ("B proprios+aspas, plural ok",    False, False, {"aspas", "proprio"}, 1, "frouxo"),
    ("C + sintagma apos determinante", True,  True,  None, 1, "frouxo"),
    ("D + sintagma solto (tudo)",      True,  False, None, 1, "frouxo"),
    ("E so sintagma >=2 tokens",       True,  False, None, 2, "frouxo"),
    ("F tudo, casa por token",         True,  False, None, 1, "token"),
    ("G proprios so multi-token",      False, False, {"aspas", "proprio"}, 2, "frouxo"),
]


def dispara(ents: list[Entidade], acervo: str, tipos, min_tokens: int,
            modo: str) -> list[str]:
    """entidades ausentes (regra dispara se a lista nao for vazia)."""
    faltando = []
    for e in ents:
        if tipos is not None and e.tipo not in tipos:
            continue
        if e.n_tokens < min_tokens:
            continue
        ok = (presente_por_token(e.texto, acervo) if modo == "token"
              else presente(e.texto, acervo, modo))
        if not ok:
            faltando.append(e.texto)
    return faltando


def main() -> None:
    exemplos, _, cru = carregar()
    certo = json.loads(SISTEMA.read_text(encoding="utf-8"))["certo"]
    rotas = json.loads(SISTEMA.read_text(encoding="utf-8"))["rotas"]
    qids = sorted(certo)

    # acervo normalizado + entidades, uma vez so'
    print("normalizando 422 acervos...", flush=True)
    acervos, ents_todas, ents_det = {}, {}, {}
    for q in qids:
        acervos[q] = normaliza("\n".join(u.text for u in exemplos[q].units))
        ents_todas[q] = extrai(exemplos[q].query, True, False)
        ents_det[q] = extrai(exemplos[q].query, True, True)

    e_abs = {q: q.endswith("_abs") for q in qids}
    n_abs_erradas = sum(1 for q in qids if e_abs[q] and not certo[q])
    n_normais_certas = sum(1 for q in qids if not e_abs[q] and certo[q])
    print(f"pote = {n_abs_erradas} _abs erradas; "
          f"exposicao = {n_normais_certas} nao-_abs certas\n")

    # ---- teto de recall: quantas _abs tem ALGUMA entidade ausente (regra D)
    teto = [q for q in qids if e_abs[q]
            and dispara(ents_todas[q], acervos[q], None, 1, "frouxo")]
    teto_erradas = [q for q in teto if not certo[q]]

    saida = {
        "pote": n_abs_erradas,
        "exposicao": n_normais_certas,
        "teto_recall_regra_mais_frouxa": {
            "das_24": len(teto), "das_10_erradas": len(teto_erradas),
            "quais_das_10": sorted(teto_erradas),
        },
        "variantes": {},
    }

    linhas = []
    for nome, usar_s, so_det, tipos, mint, modo in VARIANTES:
        ents = ents_det if so_det else ents_todas
        det = {}
        for q in qids:
            f = dispara(ents[q] if usar_s else
                        [e for e in ents[q] if e.tipo != "sintagma"],
                        acervos[q], tipos, mint, modo)
            if f:
                det[q] = f
        ganho = [q for q in det if e_abs[q] and not certo[q]]
        neutro_abs = [q for q in det if e_abs[q] and certo[q]]
        custo = [q for q in det if not e_abs[q] and certo[q]]
        neutro_n = [q for q in det if not e_abs[q] and not certo[q]]
        n_disp = len(det)
        prec = len(ganho) + len(neutro_abs)
        # recorte de temporal, para comparar com a licenca (14 recusas / 6 certas)
        t_disp = [q for q in det if rotas.get(q) == "temporal"]
        t_abs = [q for q in t_disp if e_abs[q]]
        saida["variantes"][nome] = {
            "disparos": n_disp,
            "ganho": len(ganho), "custo": len(custo),
            "liquido": len(ganho) - len(custo),
            "neutro_abs_ja_certa": len(neutro_abs),
            "neutro_normal_ja_errada": len(neutro_n),
            "recall_das_24": prec,
            "precisao_disparos_em_abs": round(prec / n_disp, 3) if n_disp else None,
            "temporal": {"disparos": len(t_disp), "em_abs": len(t_abs)},
            "quais_ganho": sorted(ganho),
            "quais_custo": sorted(custo),
            "faltando_por_pergunta": {q: det[q] for q in sorted(det)},
        }
        linhas.append((nome, n_disp, prec, len(ganho), len(custo),
                       len(ganho) - len(custo),
                       round(prec / n_disp, 3) if n_disp else 0.0,
                       len(t_disp), len(t_abs)))

    print(f"teto de recall (regra mais frouxa): {len(teto)}/24 das _abs tem "
          f"alguma entidade ausente; {len(teto_erradas)}/10 das erradas\n")
    cab = (f"{'variante':<34}{'disp':>5}{'/24':>5}{'ganho':>7}{'custo':>7}"
           f"{'liq':>6}{'prec':>7}{'temp d/abs':>12}")
    print(cab)
    print("-" * len(cab))
    for nome, d, r, g, c, l, p, td, ta in linhas:
        print(f"{nome:<34}{d:>5}{r:>5}{g:>7}{c:>7}{l:>6}{p:>7.2f}"
              f"{f'{td}/{ta}':>12}")

    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                     encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
