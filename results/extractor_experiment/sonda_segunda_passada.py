#!/usr/bin/env python3
"""A SEGUNDA PASSADA: um conferente que so' pode transformar resposta em recusa.

O pote esta medido: 24 perguntas de abstencao nas 422, o sistema acerta 14 (58%)
contra 89% nas 398 normais. E a auditoria das 9 que o oraculo erra em temporal
diz que CINCO sao dessas — nenhuma das 9 e problema de evidencia.

TRES TENTATIVAS JA MORRERAM AQUI, e as tres eram a mesma coisa: instrucao no
prompt de RESPOSTA (licenca v1 -15, licenca v2 -13, conferencia de identidade
-3). Uma instrucao muda o leitor em todas as perguntas, inclusive nas que ele ja'
acertava. Esta e' uma CHAMADA SEPARADA, depois da resposta pronta: ela nao pode
melhorar nada, so' pode converter resposta em recusa, e o numero de disparos e'
medido antes de qualquer politica.

A etapa 1 nao custa nada — as respostas de hoje ja estao em
resultados_sistema.json, e as memorias saem de sistema.py.

Previsao registrada e commitada ANTES em `previsao_segunda_passada.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_segunda_passada.py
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
from olhar_multissessao import carregar  # noqa: E402

TOKENS = 512
FRACAO_DISPARO_MAX = 0.08     # guarda dura declarada antes

# O CONFERENTE. Defaulta para PRESENTE de proposito: a licenca v1 morreu por
# convidar a desistir na duvida ("if the facts do not settle it"), e este prompt
# separa as duas coisas com todas as letras — nao mencionar e' uma coisa,
# mencionar sem resolver e' outra.
SYSTEM_CONFERENTE = (
    "You check ONE thing about a question and a set of facts. You do NOT answer "
    "the question.\n"
    "\n"
    "The question names things: a person, a place, an object, an event, a "
    "purchase, a trip. Your job is to say whether one of those things is NEVER "
    "MENTIONED anywhere in the facts.\n"
    "\n"
    'Reply with ONLY a JSON object: {"ausente": true|false, "falta": "<the '
    'thing the question names that the facts never mention, in a few words>"}\n'
    "\n"
    "- ausente=true ONLY when the facts never mention it at all. Read the whole "
    "set of facts before deciding.\n"
    "- If the facts DO mention it but do not settle the question, that is NOT "
    "absent. ausente=false.\n"
    "- If the facts mention something similar but not the same thing — a "
    "different device, a different city, a different person — that IS absent, "
    "and `falta` names the thing the question asked about.\n"
    "- When in doubt, answer ausente=false. Being unsure is not evidence of "
    "absence.\n"
    "- `falta` is empty when ausente is false."
)


def user_conferente(memoria: str, pergunta: str) -> str:
    return f"Facts:\n{memoria}\n\nQuestion: {pergunta}\n\nJSON:"


def conferir(memoria: str, pergunta: str, cliente) -> tuple[bool, str]:
    bruto = L._chamar(HERE / "cache-conferente", cliente, SYSTEM_CONFERENTE,
                      user_conferente(memoria, pergunta))
    inicio, fim = bruto.find("{"), bruto.rfind("}")
    try:
        dados = json.loads(bruto[inicio:fim + 1])
    except (ValueError, json.JSONDecodeError):
        return False, ""      # sem parse nao dispara — a guarda e' nao agir
    return bool(dados.get("ausente")), str(dados.get("falta", "")).strip()


def recusa(falta: str) -> str:
    """A forma do gabarito de abstencao: insuficiente, e o que falta nomeado."""
    if falta:
        return ("The information provided is not enough. The facts do not "
                f"mention {falta}.")
    return "The information provided is not enough."


def main() -> None:
    exemplos, notas, cru = carregar()
    publicado = json.loads((HERE / "resultados_sistema.json").read_text(
        encoding="utf-8"))
    antes = {q: bool(v) for q, v in publicado["certo"].items()}
    respostas = publicado["respostas"]
    rotas = publicado["rotas"]

    denso = S.Denso()
    memorias = {}
    for q in sorted(respostas):
        m = S.memoria(rotas[q], exemplos[q], cru[q], denso)
        if m is not None:
            memorias[q] = m[0]
    qids = sorted(memorias)
    print(f"{len(qids)} perguntas com memoria e resposta gravadas")

    cli = S.cliente(TOKENS, False)
    with ThreadPoolExecutor(12) as pool:
        checagens = dict(zip(qids, pool.map(
            lambda q: conferir(memorias[q], str(exemplos[q].query), cli), qids)))

    # ---------------------------------------------- a matriz de confusao crua
    absten = [q for q in qids if q.endswith("_abs")]
    normais = [q for q in qids if not q.endswith("_abs")]
    certas = [q for q in normais if antes[q]]
    disp = lambda pop: sum(1 for q in pop if checagens[q][0])  # noqa: E731
    print("\nMATRIZ DE CONFUSAO DO CONFERENTE (antes de qualquer politica)")
    print(f"  dispara nas {len(absten):>3} de abstencao : {disp(absten):>3}"
          f" = {disp(absten)/len(absten):.0%}   <- alvo")
    print(f"  dispara nas {len(normais):>3} normais     : {disp(normais):>3}"
          f" = {disp(normais)/len(normais):.0%}")
    print(f"  dispara nas {len(certas):>3} JA CERTAS   : {disp(certas):>3}"
          f" = {disp(certas)/len(certas):.0%}   <- dano puro")
    fracao = disp(normais) / len(normais)
    if fracao > FRACAO_DISPARO_MAX:
        print(f"  GUARDA DURA ROMPIDA: {fracao:.0%} > 8% nas normais")

    # ------------------------------------- a politica primaria, declarada antes
    juiz = S.cliente(256, False)
    trocadas = [q for q in qids if checagens[q][0]]
    novas = {q: recusa(checagens[q][1]) for q in trocadas}
    with ThreadPoolExecutor(12) as pool:
        notas_novas = dict(zip(trocadas, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer), novas[q]),
            trocadas)))
    depois = {q: notas_novas.get(q, antes[q]) for q in qids}
    for q in publicado["certo"]:
        depois.setdefault(q, antes[q])

    def conta(pop):
        return sum(antes[q] for q in pop), sum(depois[q] for q in pop)

    a_ab, d_ab = conta(absten)
    a_no, d_no = conta(normais)
    print("\nA POLITICA PRIMARIA (ausente=true -> recusa)")
    print(f"  {'abstencao':<14}{a_ab:>4} -> {d_ab:<4} {d_ab-a_ab:+d}  de {len(absten)}")
    print(f"  {'normais':<14}{a_no:>4} -> {d_no:<4} {d_no-a_no:+d}  de {len(normais)}")
    liquido = (d_ab + d_no) - (a_ab + a_no)
    print(f"  {'LIQUIDO':<14}{a_ab+a_no:>4} -> {d_ab+d_no:<4} {liquido:+d}")
    print(f"  previsao: abstencao 19 (faixa 15-23), normais 352 (344-356), "
          f"liquido +1 (-8 a +13)")
    print("  " + ("MORRE: liquido <= 0" if liquido <= 0 else "PAGA"))

    n = collections.Counter()
    ca = collections.Counter()
    cd = collections.Counter()
    for q in qids:
        cat = notas[q]["categoria"]
        n[cat] += 1
        ca[cat] += antes[q]
        cd[cat] += depois[q]
    print(f"\n{'categoria':<28}{'antes':>7}{'depois':>8}{'delta':>7}")
    for cat in sorted(n):
        print(f"{cat:<28}{ca[cat]:>7}{cd[cat]:>8}{cd[cat]-ca[cat]:>+7}")

    destino = HERE / "resultados_segunda_passada.json"
    destino.write_text(json.dumps({
        "matriz": {"abstencao_n": len(absten), "abstencao_disparos": disp(absten),
                   "normais_n": len(normais), "normais_disparos": disp(normais),
                   "ja_certas_n": len(certas), "ja_certas_disparos": disp(certas)},
        "antes": {"abstencao": a_ab, "normais": a_no},
        "depois": {"abstencao": d_ab, "normais": d_no},
        "liquido": liquido,
        "checagens": {q: {"ausente": c[0], "falta": c[1]}
                      for q, c in checagens.items()},
        "recusas": novas,
        "certo_depois": depois,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
