#!/usr/bin/env python3
"""Quem fica fora de alcance no teto — e quanto disso e' defeito do MEDIDOR.

As etiquetas foram fixadas ANTES em `previsao_teto_quatro.json`:

  M1  gabarito RUBRICA: descreve uma preferencia ("The user would prefer...")
      em vez de afirmar um valor. Nao ha' conteudo-chave a afirmar.
  M2  pergunta _abs: gabarito pede abstencao e o prompt do leitor nao da licenca
      para se abster (a licenca custou -15 em 156, licao 3).
  M3  desacordo a favor: substring_match_relaxed diz certo, corretor LLM diz
      errado.
  M4  furo conhecido do corretor (anti-espingarda chaveia na forma do GABARITO)
      — etiquetado por leitura, entra por `M4_MANUAL`.

Uso: /home/loterio/anaconda3/bin/python3 .../auditar_teto_quatro.py [categoria]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

RUBRICA = re.compile(r"\b(would|might|may|do)( not)? (prefer|appreciate)\b", re.I)
# Preenchido DEPOIS de ler os 28 casos, que e' o que a previsao declarou para M4.
# Dois entraram, um ficou de fora de proposito:
#   6e984302  ouro "I got my own set of sculpting tools", resposta "modeling tool
#             set, wire cutter, and sculpting mat" — e' o MESMO set, itemizado.
#             O texto diz "my own set of sculpting tools, including a modeling
#             tool set, a wire cutter, and a sculpting mat".
#   6ade9755  ouro "Serenity Yoga", resposta "Serenity Yoga and home" — a
#             resposta AFIRMA o ouro e acrescenta um detalhe verdadeiro, que a
#             propria regra do corretor diz aceitar.
#   cc539528  NAO entra. Ouro "Ruby, Python, or PHP", resposta com seis
#             linguagens. Aqui a recusa do corretor e' defensavel: a pergunta
#             pede as que foram recomendadas, e tres das seis nao foram. Contar
#             isto como furo do corretor seria inflar a conta a meu favor.
M4_MANUAL: set[str] = {"6e984302", "6ade9755"}


def etiquetas(qid: str, gold: str, certo: bool, casador: bool) -> list[str]:
    tags = []
    if RUBRICA.search(gold):
        tags.append("M1")
    if qid.endswith("_abs"):
        tags.append("M2")
    if casador and not certo:
        tags.append("M3")
    if qid in M4_MANUAL:
        tags.append("M4")
    return tags


def main() -> None:
    exemplos, notas, _ = carregar()
    dados = json.loads((HERE / "resultados_teto_quatro.json").read_text(
        encoding="utf-8"))
    so = sys.argv[1] if len(sys.argv) > 1 else None
    resumo = {}
    for categoria, d in dados.items():
        if so and categoria != so:
            continue
        braco = d["cru_pensando"]
        erradas = [q for q, v in braco["certo"].items() if not v]
        conta = {"M1": 0, "M2": 0, "M3": 0, "M4": 0, "S": 0}
        print(f"\n{'=' * 78}\n{categoria}: teto {d['com_raciocinio']}/{d['n']} "
              f"= {d['com_raciocinio']/d['n']:.0%}, hoje {d['hoje']}/{d['n']} "
              f"= {d['hoje']/d['n']:.0%}, fora de alcance {len(erradas)}")
        for q in sorted(erradas):
            gold = str(exemplos[q].gold_answer)
            tags = etiquetas(q, gold, braco["certo"][q], braco["matcher"][q])
            for t in tags:
                conta[t] += 1
            if not tags:
                conta["S"] += 1
            print(f"\n--- {q}  [{','.join(tags) or 'S'}]"
                  f"  hoje={'ok' if d['hoje_por_pergunta'].get(q) else 'erro'}")
            print(f"P: {str(exemplos[q].query)[:220]}")
            print(f"G: {gold[:320]}")
            print(f"R: {braco['respostas'][q][:320]}")
        uniao = sum(1 for q in erradas
                    if etiquetas(q, str(exemplos[q].gold_answer),
                                 braco["certo"][q], braco["matcher"][q]))
        resumo[categoria] = {
            "fora_de_alcance": len(erradas), "M1": conta["M1"], "M2": conta["M2"],
            "M3": conta["M3"], "M4": conta["M4"], "so_sistema": conta["S"],
            "medidor_uniao": uniao,
            "fracao_medidor": uniao / len(erradas) if erradas else 0.0,
        }
    print(f"\n{'=' * 78}\nRESUMO")
    for c, r in resumo.items():
        print(f"  {c:<28} fora {r['fora_de_alcance']:>3}   "
              f"M1 {r['M1']:>3} M2 {r['M2']:>3} M3 {r['M3']:>3} M4 {r['M4']:>3}   "
              f"medidor {r['medidor_uniao']:>3} = {r['fracao_medidor']:.0%}   "
              f"so' sistema {r['so_sistema']:>3}")
    (HERE / "resultados_teto_quatro_auditoria.json").write_text(
        json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
