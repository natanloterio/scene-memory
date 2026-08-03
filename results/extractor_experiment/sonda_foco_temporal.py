#!/usr/bin/env python3
"""O SELETOR DE FOCO em temporal — o sexto eixo, e a evidencia dele e' o oraculo.

Eu escrevi que acabava a lista de mecanismos. Existe um sexto: o ORACULO usa o
MESMO leitor, o MESMO prompt e o MESMO raciocinio, le' 5.207 palavras em vez de
79 mil, e acerta a maioria das 11 que o sistema erra. A diferenca entre os dois
nao e' cobertura — o acervo tem 100% por construcao — e' FOCO.

NAO E' O SELETOR QUE JA MORREU. Aquele rodou na rota de contagem, escolhendo
entre as unidades do top-10, e comprava COBERTURA. Aqui a cobertura ja' esta em
100% e a hipotese e' a inversa: com tudo na mesa, tirar o que nao serve.

CONTRA: a curva de k em temporal e' monotonica — cortar de 20 para 10 custou 5
perguntas, de 10 para 5 custou outras 5. Cortar sempre doeu. A aposta e' que
cortar por RELEVANCIA JULGADA e' diferente de cortar por posicao no ranking.

TELA BARATA, a terceira desta sessao. Barra >= 4 das 11.

Previsao registrada e commitada ANTES em `previsao_foco_temporal.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_foco_temporal.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

TOKENS_SELETOR = 512
TOKENS = 8192
FIXA_MIN = 4
POOL = 2

SYSTEM_SELETOR = (
    "You are given a numbered list of conversation sessions and one question. "
    "You do NOT answer the question.\n"
    "\n"
    "Name the sessions that are needed to answer it. Include a session when it "
    "mentions anything the question asks about — the person, the place, the "
    "object, the event, the date. Leave out sessions about other topics.\n"
    "\n"
    'Reply with ONLY a JSON object: {"sessoes": [<numbers>]}\n'
    "\n"
    "- Be generous when unsure: a session left out cannot be read again.\n"
    "- If the question asks to compare or count several things, include EVERY "
    "session that holds one of them.\n"
    "- Empty list only when no session mentions anything the question names."
)


def numerado(exemplo, cru_item):
    """(texto numerado e datado, [blocos]) — a mesma renderizacao, com indice."""
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    blocos = []
    for i, u in enumerate(exemplo.units):
        dia = datas[u.ts].split(" (")[0]
        blocos.append((i, dia, u.text))
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    texto = "\n\n".join([f"Today: {hoje}"]
                        + [f"[SESSION {i}] [{d}]\n{t}" for i, d, t in blocos])
    return texto, blocos, hoje


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    alvos = sorted(q for q, r in pub["rotas"].items()
                   if r == "temporal" and not base.get(q))
    montado = {}
    for q in alvos:
        m = numerado(exemplos[q], cru[q])
        if m is not None:
            montado[q] = m
    qids = sorted(montado)
    print(f"TELA nas {len(qids)} que o flash erra na rota temporal")

    sel = S.cliente(TOKENS_SELETOR, False)

    def escolher(q):
        texto = montado[q][0]
        bruto = L._chamar(HERE / "cache-foco", sel, SYSTEM_SELETOR,
                          f"{texto}\n\nQuestion: {exemplos[q].query}\n\nJSON:")
        try:
            i, f = bruto.find("{"), bruto.rfind("}")
            nums = json.loads(bruto[i:f + 1]).get("sessoes", [])
            return [int(n) for n in nums if isinstance(n, (int, float, str))
                    and str(n).isdigit()]
        except (ValueError, json.JSONDecodeError, TypeError):
            return []

    with ThreadPoolExecutor(POOL) as pool:
        escolhas = dict(zip(qids, pool.map(escolher, qids)))

    memorias = {}
    for q in qids:
        _, blocos, hoje = montado[q]
        idx = [i for i in escolhas[q] if 0 <= i < len(blocos)]
        if not idx:
            idx = list(range(len(blocos)))     # seletor vazio: cai no acervo
        memorias[q] = "\n\n".join(
            [f"Today: {hoje}"]
            + [f"[{blocos[i][1]}]\n{blocos[i][2]}" for i in idx])

    print(f"  sessoes escolhidas: mediana "
          f"{statistics.median(len(escolhas[q]) for q in qids):.0f} de "
          f"{statistics.median(len(montado[q][1]) for q in qids):.0f}")
    print(f"  palavras: {statistics.mean(len(memorias[q].split()) for q in qids):.0f}"
          f" (o acervo tem ~79 mil)")

    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(POOL) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_PROJETO) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(4) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    total = sum(certo.values())
    print(f"\n  o foco acerta {total}/{len(qids)}   barra >= {FIXA_MIN}")
    print(f"  previsao 3, faixa 1-6")
    print("  " + ("LICENCA PARA RODAR AS 129" if total >= FIXA_MIN else "MORRE AQUI"))
    for q in qids:
        if certo[q]:
            print(f"    consertou {q}: {str(exemplos[q].query)[:80]}")

    destino = HERE / "resultados_foco_temporal.json"
    destino.write_text(json.dumps(
        {"n": len(qids), "acertou": total, "barra": FIXA_MIN,
         "escolhas": escolhas, "certo": certo, "respostas": respostas},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
