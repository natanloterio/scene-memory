#!/usr/bin/env python3
"""O TETO de temporal com licenca GATEADA — zero chamada de modelo.

O teto sem licenca (124, oficial) e o teto com licenca (125) se complementam:
o primeiro perde as 6 _abs, o segundo perde 5 respondiveis por recusa indevida.
A intersecao dos inalcancaveis e' 2 perguntas — o leitor acerta individualmente
131 das 133. O que falta e' o MECANISMO que decide quando abster, e ele existe:
a regra de busca literal de ausencia (integrar_busca_ausencia.regra, politica B
do sistema).

TRES CELULAS, todas de notas ja pagas (nenhuma chamada):
  G-acervo   gate real: regra sobre o ACERVO INTEIRO (o que o sistema ve).
             Dispara -> nota do braco COM licenca; nao -> SEM licenca.
  G-ouro     tudo-a-favor: a mesma regra sobre o texto OURO da pergunta.
  uniao      seletor perfeito (informativo, NUNCA teto: e' oraculo de selecao).

BARRA (previsao commitada antes): a meta segue viavel em construcao se
G-ouro >= 128. G-acervo diz quanto o gate de hoje entrega desse potencial.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_teto_temporal_gateado.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from busca_ausencia import acervo_texto, extrai, normaliza, presente_janela  # noqa: E402
from integrar_busca_ausencia import regra  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

CATEGORIA = "temporal-reasoning"


def gate_sobre(texto_normalizado: str, query: str) -> bool:
    """a MESMA regra da politica B, com o texto trocado."""
    return any(e.tipo in {"aspas", "proprio"}
               and not presente_janela(e.texto, texto_normalizado, 8)
               for e in extrai(query, True, False))


def main() -> None:
    exemplos, notas, cru = carregar()
    sem = json.loads((HERE / "resultados_teto_oficial.json").read_text(
        encoding="utf-8"))[CATEGORIA]["cru_pensando"]["certo"]
    com = json.loads((HERE / "resultados_teto_temporal_licenca.json").read_text(
        encoding="utf-8"))["certo"]
    alvos = sorted(com)
    assert set(sem) == set(com), "os dois bracos precisam das mesmas 133"

    ouro_texto = {}
    for q in alvos:
        sids = set(cru[q].get("answer_session_ids", []))
        ouro_texto[q] = normaliza("\n".join(
            u.text for u in exemplos[q].units if u.session_id in sids))

    g_acervo = {q: bool(regra(exemplos[q])) for q in alvos}
    g_ouro = {q: gate_sobre(ouro_texto[q], str(exemplos[q].query))
              for q in alvos}

    n = len(alvos)
    t_sem = sum(bool(sem[q]) for q in alvos)
    t_com = sum(bool(com[q]) for q in alvos)
    celulas = {}
    for nome, gate in (("G-acervo", g_acervo), ("G-ouro", g_ouro)):
        certo = {q: bool(com[q]) if gate[q] else bool(sem[q]) for q in alvos}
        t = sum(certo.values())
        disparos = sum(gate.values())
        abs_ok = sum(certo[q] for q in alvos if q.endswith("_abs"))
        celulas[nome] = {"teto": t, "disparos": disparos,
                         "abs_certas": abs_ok, "certo": certo}
        print(f"  {nome:<10} teto {t}/{n} = {t/n:.0%}   "
              f"disparos {disparos}   _abs certas {abs_ok}/6")
    uniao = sum(1 for q in alvos if sem[q] or com[q])
    print(f"  {'uniao':<10} {uniao}/{n}  (seletor perfeito — informativo, "
          f"nunca teto)")
    print(f"\n  sem licenca {t_sem}, com licenca {t_com}, alvo da meta 128")
    go = celulas["G-ouro"]["teto"]
    print("  G-ouro >= 128? " + ("SIM — a meta segue viavel em construcao"
                                 if go >= 128 else
                                 f"NAO ({go}) — a meta nao fecha nem com gate "
                                 f"tudo-a-favor sobre este leitor"))

    (HERE / "resultados_teto_temporal_gateado.json").write_text(json.dumps({
        "n": n, "sem_licenca": t_sem, "com_licenca": t_com, "uniao": uniao,
        "alvo": 128,
        **{k: {kk: vv for kk, vv in v.items() if kk != "certo"}
           for k, v in celulas.items()},
        "certo_G_acervo": celulas["G-acervo"]["certo"],
        "certo_G_ouro": celulas["G-ouro"]["certo"],
        "gate_acervo": g_acervo, "gate_ouro": g_ouro,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_teto_temporal_gateado.json")


if __name__ == "__main__":
    main()
