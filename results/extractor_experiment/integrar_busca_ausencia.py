#!/usr/bin/env python3
"""O numero de SISTEMA da regra de busca por ausencia, por categoria.

Politica: roda a regra antes do leitor; onde ela dispara, a resposta e'
"not mentioned"; onde nao dispara, a resposta atual fica intacta.

Duas politicas medidas lado a lado:
  A — regra em TODAS as rotas (nao ajustada)
  B — regra so' na rota temporal (ajustada: a rota foi escolhida DEPOIS de ver
      onde o custo caiu, e isso fica dito)

A linha de base e' o sistema de hoje, 461/500, remontado de
resultados_k_temporal.json (k0) + resultados_acervo_rotas.json + KU combinado —
NAO resultados_sistema.json, que e' a configuracao antiga de 375/422.

Zero chamadas de modelo: toda nota usada ja' existe em cache.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import acervo_texto, extrai, presente_janela  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from scene_memory import datasets  # noqa: E402

SAIDA = HERE / "resultados_busca_ausencia_sistema.json"
ALVO = {"multi-session": 116, "single-session-assistant": 53,
        "single-session-user": 67, "single-session-preference": 30,
        "temporal-reasoning": 127, "knowledge-update": 75}


def regra(exemplo) -> list[str]:
    acervo = acervo_texto(exemplo.units, False)
    return [e.texto for e in extrai(exemplo.query, True, False)
            if e.tipo in {"aspas", "proprio"}
            and not presente_janela(e.texto, acervo, 8)]


def base_atual():
    """(certo, rota, resposta) por pergunta, das 422 + 78 de KU."""
    kt = json.loads((HERE / "resultados_k_temporal.json").read_text())["k0"]
    ar = json.loads((HERE / "resultados_acervo_rotas.json").read_text())
    ku = json.loads((HERE / "resultados_ku_combinado.json").read_text())
    certo, rota, resp = {}, {}, {}
    for q, c in kt["certo"].items():
        certo[q], rota[q] = c, "temporal"
        resp[q] = kt["respostas"].get(q, "")
    for nome, v in ar.items():
        for q, c in v["certo"].items():
            certo[q], rota[q] = c, nome
            resp[q] = v.get("respostas", {}).get(q, "")
    for q, c in ku["certo"].items():
        certo[q], rota[q] = c, "ku"
        resp[q] = ku["respostas"].get(q, "")
    return certo, rota, resp


def main() -> None:
    exemplos, _, cru = carregar()
    exemplos.update({e.id: e for e in datasets.load("lme_ku_s")})
    certo, rota, resp = base_atual()
    categoria = {q: (cru[q]["question_type"] if q in cru else "knowledge-update")
                 for q in certo}

    disparo = {q: f for q in sorted(certo) if (f := regra(exemplos[q]))}

    politicas = {"A todas as rotas": lambda q: True,
                 "B so temporal": lambda q: rota[q] == "temporal",
                 "C fora de recomendacao": lambda q: rota[q] != "recomendacao"}

    saida = {"base_461": {}, "politicas": {}}
    base_cat = collections.Counter()
    base_tot = collections.Counter()
    for q, c in certo.items():
        base_cat[categoria[q]] += c
        base_tot[categoria[q]] += 1
    saida["base_461"] = {c: [base_cat[c], base_tot[c]] for c in sorted(base_tot)}

    for nome, filtro in politicas.items():
        fogo = {q: f for q, f in disparo.items() if filtro(q)}
        virou, ja_errada, quebrou, ja_recusa = [], [], [], []
        novo = dict(certo)
        for q in fogo:
            e_abs = q.endswith("_abs")
            if e_abs and not certo[q]:
                novo[q] = True
                virou.append(q)
            elif e_abs and certo[q]:
                ja_recusa.append(q)          # ja' recusava, segue certa
            elif certo[q]:
                novo[q] = False
                quebrou.append(q)
            else:
                ja_errada.append(q)          # dano latente
        cat = collections.Counter()
        for q, c in novo.items():
            cat[categoria[q]] += c
        saida["politicas"][nome] = {
            "disparos": len(fogo), "virou": sorted(virou),
            "quebrou": sorted(quebrou),
            "ja_recusava_segue_certa": sorted(ja_recusa),
            "dano_latente_ja_errada": sorted(ja_errada),
            "liquido": len(virou) - len(quebrou),
            "total": sum(novo.values()),
            "por_categoria": {c: [cat[c], base_tot[c]] for c in sorted(base_tot)},
            "indicadores_movidos": [
                c for c in sorted(base_tot) if cat[c] != base_cat[c]],
            "indicadores_superados_antes": [
                c for c in sorted(base_tot) if base_cat[c] > ALVO[c]],
            "indicadores_superados_depois": [
                c for c in sorted(base_tot) if cat[c] > ALVO[c]],
        }

    # ------------------------------------------------------------- impressao
    nomes = list(politicas)
    cab = f"{'categoria':<28}{'alvo':>6}{'hoje':>7}" + "".join(
        f"{n.split()[0]:>7}" for n in nomes)
    print(cab)
    print("-" * len(cab))
    for c in sorted(base_tot):
        marca = lambda v: f"{v}" + ("*" if v > ALVO[c] else "")  # noqa: E731
        linha = f"{c:<28}{ALVO[c]:>6}{marca(base_cat[c]):>7}"
        for n in nomes:
            linha += f"{marca(saida['politicas'][n]['por_categoria'][c][0]):>7}"
        print(linha)
    linha = f"{'TOTAL':<28}{sum(ALVO.values()):>6}{sum(base_cat.values()):>7}"
    for n in nomes:
        linha += f"{saida['politicas'][n]['total']:>7}"
    print(linha + "   (* supera a concorrencia)")

    for nome in politicas:
        p = saida["politicas"][nome]
        print(f"\n{nome}: {p['disparos']} disparos | "
              f"virou {len(p['virou'])} | quebrou {len(p['quebrou'])} | "
              f"ja recusava {len(p['ja_recusava_segue_certa'])} | "
              f"dano latente {len(p['dano_latente_ja_errada'])}")
        print(f"  indicadores movidos: {p['indicadores_movidos'] or 'NENHUM'}")
        if p["quebrou"]:
            print(f"  quebrou: {p['quebrou']}")
        if p["dano_latente_ja_errada"]:
            print(f"  dano latente: {p['dano_latente_ja_errada']}")

    SAIDA.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                     encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
