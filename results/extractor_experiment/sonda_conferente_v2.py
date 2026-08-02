#!/usr/bin/env python3
"""O CONFERENTE V2 — testado pelo lado barato, so' onde o v1 ja' disparou.

O v1 tem 96% de recall no alvo e morre de especificidade: dispara em 20% das
perguntas que ja' estavam certas. A causa esta na saida dele — o campo `falta`
dos falsos positivos nomeia a RESPOSTA, nao a entidade:

  "How much did I spend on each coffee mug?"        falta: "the price per mug"
  "How many years older is my grandma than me?"     falta: "the user's age"
  "How much money did I raise in total?"            falta: "the total raised"

Resposta de agregacao nunca esta escrita em lugar nenhum: ela e' calculada. O v1
separava "nunca mencionado" de "mencionado sem resolver" e faltou o terceiro
caso, valor DERIVADO.

ASSIMETRIA DECLARADA ANTES: este teste roda so' nas 115 em que o v1 disparou.
Resultado ruim mata o v2 sem apelacao; resultado bom nao e' o braco, e' licenca
para rodar as 422 e medir de verdade.

Previsao registrada e commitada ANTES em `previsao_conferente_v2.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_conferente_v2.py
"""
from __future__ import annotations

import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
import sonda_segunda_passada as P1  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

TOKENS = 512
MANTER_ABSTENCAO_MIN = 20      # das 23 do v1
MANTER_FALSOS_MAX = 10         # dos 72 do v1

SYSTEM_CONFERENTE_V2 = (
    "You check ONE thing about a question and a set of facts. You do NOT answer "
    "the question, and you do NOT check whether the answer can be worked out.\n"
    "\n"
    "STEP 1. List the concrete things the question NAMES: a person, a place, an "
    "object, a device, a purchase, a trip, an event, an activity. Only things "
    "that have a name or a description in the question itself.\n"
    "\n"
    "STEP 2. For each one, decide whether the facts mention it ANYWHERE.\n"
    "\n"
    'Reply with ONLY a JSON object: {"ausente": true|false, "falta": "<the '
    'named thing the facts never mention, in a few words>"}\n'
    "\n"
    "- ausente=true ONLY when one of those named things appears NOWHERE in the "
    "facts. Read the whole set of facts before deciding.\n"
    "- A QUANTITY IS NEVER THE MISSING THING. A total, a count, a sum, an "
    "average, a price per item, a number of days between two dates, someone's "
    "age — these are worked out FROM the facts and are almost never written "
    "down. If the named things are all there and only the number is not "
    "spelled out, answer ausente=false. This is the single most common mistake: "
    "do not report the answer as missing.\n"
    "- If the facts mention the thing but do not settle the question, that is "
    "NOT absent. ausente=false.\n"
    "- If the facts mention something similar but not the same thing — a "
    "different device, a different city, a different person — that IS absent, "
    "and `falta` names the thing the question asked about.\n"
    "- When in doubt, answer ausente=false. Being unsure is not evidence of "
    "absence.\n"
    "- `falta` is empty when ausente is false."
)


def conferir_v2(memoria: str, pergunta: str, cliente) -> tuple[bool, str]:
    bruto = L._chamar(HERE / "cache-conferente2", cliente, SYSTEM_CONFERENTE_V2,
                      P1.user_conferente(memoria, pergunta))
    inicio, fim = bruto.find("{"), bruto.rfind("}")
    try:
        dados = json.loads(bruto[inicio:fim + 1])
    except (ValueError, json.JSONDecodeError):
        return False, ""
    return bool(dados.get("ausente")), str(dados.get("falta", "")).strip()


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    v1 = json.loads((HERE / "resultados_segunda_passada.json").read_text(
        encoding="utf-8"))["checagens"]

    disparou = [q for q, c in v1.items() if c["ausente"]]
    abst = [q for q in disparou if q.endswith("_abs")]
    falsos = [q for q in disparou if not q.endswith("_abs") and pub["certo"][q]]
    outros = [q for q in disparou
              if not q.endswith("_abs") and not pub["certo"][q]]
    print(f"o v1 disparou em {len(disparou)}: {len(abst)} de abstencao, "
          f"{len(falsos)} falsos em JA CERTAS, {len(outros)} em ja erradas")

    denso = S.Denso()
    memorias = {}
    for q in disparou:
        m = S.memoria(pub["rotas"][q], exemplos[q], cru[q], denso)
        if m is not None:
            memorias[q] = m[0]

    cli = S.cliente(TOKENS, False)
    alvos = [q for q in disparou if q in memorias]
    with ThreadPoolExecutor(12) as pool:
        v2 = dict(zip(alvos, pool.map(
            lambda q: conferir_v2(memorias[q], str(exemplos[q].query), cli),
            alvos)))

    mantem = lambda pop: sum(1 for q in pop if q in v2 and v2[q][0])  # noqa: E731
    m_ab, m_fa, m_ou = mantem(abst), mantem(falsos), mantem(outros)
    print("\nO QUE O V2 MANTEM DOS DISPAROS DO V1")
    print(f"  {'abstencao':<22}{m_ab:>4}/{len(abst):<4}"
          f"  barra >= {MANTER_ABSTENCAO_MIN}"
          f"   {'PASSA' if m_ab >= MANTER_ABSTENCAO_MIN else 'FALHA'}")
    print(f"  {'falsos em JA CERTAS':<22}{m_fa:>4}/{len(falsos):<4}"
          f"  barra <= {MANTER_FALSOS_MAX}"
          f"   {'PASSA' if m_fa <= MANTER_FALSOS_MAX else 'FALHA'}")
    print(f"  {'em ja erradas':<22}{m_ou:>4}/{len(outros):<4}  (nao custa nada)")
    passou = m_ab >= MANTER_ABSTENCAO_MIN and m_fa <= MANTER_FALSOS_MAX
    print(f"\n  {'LICENCA PARA RODAR AS 422' if passou else 'MORRE AQUI'}")

    por_rota = collections.Counter()
    for q in falsos:
        if q in v2 and v2[q][0]:
            por_rota[pub["rotas"][q]] += 1
    if por_rota:
        print(f"  falsos que sobraram, por rota: {dict(por_rota)}")

    lim = sum(1 for q in falsos if q in v2 and not v2[q][0])
    print(f"  falsos LIMPOS pela proibicao de valor derivado: {lim}/{len(falsos)}")

    destino = HERE / "resultados_conferente_v2.json"
    destino.write_text(json.dumps({
        "v1_disparos": len(disparou),
        "mantem": {"abstencao": [m_ab, len(abst)],
                   "falsos_em_ja_certas": [m_fa, len(falsos)],
                   "em_ja_erradas": [m_ou, len(outros)]},
        "barras": {"abstencao_min": MANTER_ABSTENCAO_MIN,
                   "falsos_max": MANTER_FALSOS_MAX},
        "passou": passou,
        "checagens": {q: {"ausente": c[0], "falta": c[1]} for q, c in v2.items()},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
