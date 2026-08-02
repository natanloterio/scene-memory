#!/usr/bin/env python3
"""A LICENCA V3: abster MENOS, num caso nomeado.

As quatro tentativas anteriores em abstencao queriam abster mais e morreram. Esta
vai na direcao contraria, e o pote esta medido: das 21 recusas que o sistema da'
nas 422, DOZE estao certas e NOVE sao falsas — oito delas na rota de contagem,
a unica que tem a licenca no prompt.

O DEFEITO TEM NOME e apareceu duas vezes hoje, dos dois lados do sistema. O
conferente da segunda passada procurava a RESPOSTA em vez da ENTIDADE; a licenca
e' lida como "a resposta nao esta escrita" em vez de "a coisa perguntada nunca
foi mencionada". Resposta de agregacao nunca esta escrita:

  "How many days did it take me to finish 'The Nightingale'?"       -> not mentioned
  "How many days did I spend on my solo camping trip to Yosemite?"  -> not mentioned
  "How many weeks in total do I spend reading X, Y and Z?"          -> not mentioned

O oraculo acerta as tres.

A CLAUSULA JA FOI MEDIDA. No conferente v2 ela limpou 24 dos 72 falsos positivos
sem perder um unico disparo verdadeiro — 23 de 23. E' o mesmo texto, do outro
lado.

UMA VARIAVEL: so' a rota de contagem, so' a licenca. Memoria, leitor, orcamento
e raciocinio identicos byte a byte ao sistema de hoje.

Previsao registrada e commitada ANTES em `previsao_licenca_v3.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_licenca_v3.py
"""
from __future__ import annotations

import collections
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402
from sonda_escada import LICENCA  # noqa: E402

ROTA = "contagem"
TOKENS = 8192
PERDA_MAX_DAS_CERTAS = 4        # guarda dura declarada antes
RECUSA = re.compile(r"not mentioned|do not mention|does not mention|not enough|"
                    r"cannot determine|no record|isn.t mentioned", re.I)

# A clausula, palavra por palavra a mesma que funcionou no conferente v2.
CLAUSULA = (
    " A total, a count, a sum, an average, a price per item, a number of days "
    "between two dates — these are worked out FROM the facts and are almost "
    "never written down anywhere. If the facts contain what is needed to work "
    "the answer out, that is NOT a reason to say \"not mentioned\": work it out "
    "and answer."
)
LICENCA_V3 = LICENCA + CLAUSULA


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    alvos = sorted(q for q, r in pub["rotas"].items() if r == ROTA)
    antes = {q: bool(pub["certo"][q]) for q in alvos}

    recusou = [q for q in alvos if RECUSA.search(pub["respostas"][q] or "")]
    certas = [q for q in recusou if antes[q]]
    falsas = [q for q in recusou if not antes[q]]
    outras = [q for q in alvos if q not in recusou]
    print(f"rota {ROTA}: {len(alvos)} perguntas, {sum(antes.values())} certas hoje")
    print(f"  recusas: {len(recusou)}  ({len(certas)} certas, {len(falsas)} falsas)")
    print(f"  outras : {len(outras)}")

    denso = S.Denso()
    memorias = {}
    for q in alvos:
        m = S.memoria(ROTA, exemplos[q], cru[q], denso)
        if m is not None:
            memorias[q] = m[0]
    qids = [q for q in alvos if q in memorias]

    cli = S.cliente(TOKENS, True)
    system = SYSTEM_ENUMERAR_V2 + LICENCA_V3
    with ThreadPoolExecutor(12) as pool:
        saidas = dict(zip(qids, pool.map(
            lambda q: extrair_resposta(L._chamar(
                L.CACHE_RESPOSTA, cli, system,
                L.user_leitor(memorias[q], str(exemplos[q].query)))), qids)))
    respostas = {q: s[0] for q, s in saidas.items()}
    sem_linha = sum(1 for s in saidas.values() if not s[1])

    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        depois = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in alvos:
        depois.setdefault(q, antes[q])

    def conta(pop):
        return sum(antes[q] for q in pop), sum(bool(depois[q]) for q in pop)

    print("\nAS TRES POPULACOES, SEPARADAS")
    for nome, pop in (("recusas FALSAS", falsas), ("recusas CERTAS", certas),
                      ("as outras", outras)):
        a, d = conta(pop)
        print(f"  {nome:<16}{a:>4} -> {d:<4} {d-a:+d}   de {len(pop)}")
    perdeu = sum(1 for q in certas if antes[q] and not depois[q])
    if perdeu >= PERDA_MAX_DAS_CERTAS:
        print(f"  GUARDA DURA ROMPIDA: perdeu {perdeu} das {len(certas)} certas")

    a, d = conta(alvos)
    print(f"\n  {'ROTA CONTAGEM':<16}{a:>4} -> {d:<4} {d-a:+d}   de {len(alvos)}")
    print(f"  previsao: 118, faixa 112-123.  respostas sem linha ANSWER: {sem_linha}")
    print("  " + ("MORRE: <= 115" if d <= 115 else "PAGA"))

    n = collections.Counter()
    ca = collections.Counter()
    cd = collections.Counter()
    for q in alvos:
        cat = notas[q]["categoria"]
        n[cat] += 1
        ca[cat] += antes[q]
        cd[cat] += bool(depois[q])
    print(f"\n{'categoria (dentro da rota)':<30}{'antes':>7}{'depois':>8}{'delta':>7}")
    for cat in sorted(n):
        print(f"{cat:<30}{ca[cat]:>7}{cd[cat]:>8}{cd[cat]-ca[cat]:>+7}")

    destino = HERE / "resultados_licenca_v3.json"
    destino.write_text(json.dumps({
        "rota": ROTA, "n": len(alvos), "antes": a, "depois": d,
        "recusas_falsas": conta(falsas), "recusas_certas": conta(certas),
        "outras": conta(outras), "perdeu_das_certas": perdeu,
        "sem_linha_answer": sem_linha,
        "por_categoria": {c: [ca[c], cd[c], n[c]] for c in n},
        "certo": {q: bool(depois[q]) for q in alvos}, "respostas": respostas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
