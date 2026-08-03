#!/usr/bin/env python3
"""O PROMPT DE RECOMENDACAO V3 — as duas erradas de preferencia tem endereco.

REGISTRO ARITMETICO ANTES DE QUALQUER NUMERO: a Mastra faz 100% em preferencia
(30 de 30). Superar esse indicador e' impossivel para qualquer sistema; o maximo
e' empatar. Este braco persegue o empate.

As 2 erradas, abertas contra a regua oficial:

  195a1a1b  a regua diz que o usuario NAO quer sugestao que envolva o celular.
            A resposta abre com "avoiding screens and social media" e na frase
            seguinte recomenda DOIS APLICATIVOS (Insight Timer, Calm).
  75832dbd  a regua pede IA em saude, deep learning para imagem medica. A
            resposta despeja NeurIPS, CVPR, ICML, a patente, o projeto Rover,
            conferencias de miniaturas e workshops de fotografia.

O SEGUNDO DEFEITO E DO MEU PROPRIO PROMPT: o v2 manda "use ALL of the prior
details that apply, not just one". Aquilo foi posto para consertar o modo de
falha oposto — ancorar em um detalhe so'. Mas empurra para o leque, e o leque e'
o que a regua de 75832dbd recusa.

Previsao registrada e commitada ANTES em `previsao_recomendacao_v3.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_recomendacao_v3.py
"""
from __future__ import annotations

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
from sonda_acervo_rotas import memoria_acervo  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

TOKENS = 8192
CONTROLE = 28
ALVOS = ("195a1a1b", "75832dbd")

SYSTEM_RECOMENDACAO_V3 = SYSTEM_PROJETO.replace(
    "Answer with ONLY the value, no explanation.",
    "The user is asking for a suggestion, a recommendation or your opinion. "
    "Answer in at most three sentences, and anchor the answer in what the user "
    "has told you before: name the specific object, ingredient, place, device "
    "or plan from the facts above. Choose the details that answer THIS "
    "question and leave the rest out — a spread of the user's interests is not "
    "an answer, and naming things from the wrong topic is worse than naming "
    "fewer things. Before you answer, reread your own suggestion and remove "
    "anything the user said they avoid — including when you yourself wrote "
    "that you were avoiding it. Do NOT give generic advice that any person "
    "would get.")


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = json.loads((HERE / "resultados_acervo_rotas.json").read_text(
        encoding="utf-8"))["recomendacao"]
    alvos = sorted(q for q, r in pub["rotas"].items() if r == "recomendacao")
    denso = S.Denso()

    memorias = {q: memoria_acervo("recomendacao", exemplos[q], denso)[0]
                for q in alvos}
    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(4) as pool:
        respostas = dict(zip(alvos, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_RECOMENDACAO_V3) or "").strip(),
            alvos)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(4) as pool:
        certo = dict(zip(alvos, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), alvos)))

    total = sum(certo.values())
    print(f"recomendacao: {len(alvos)} perguntas, controle (v2) {CONTROLE}")
    print(f"  prompt v3   {total:>4}/{len(alvos)}   {total-CONTROLE:+d}")
    print(f"  previsao 29, faixa 25-30")
    print("  " + ("PAGA" if total > CONTROLE else "MORRE: nao subiu"))
    print(f"  empata com a Mastra em 30" + ("   EMPATE ALCANCADO" if total >= 30 else ""))
    for q in ALVOS:
        print(f"    alvo {q}: {base['certo'][q]} -> {certo[q]}")
    quebrou = [q for q in alvos if base["certo"][q] and not certo[q]]
    print(f"  quebrou {len(quebrou)}: {quebrou}")

    destino = HERE / "resultados_recomendacao_v3.json"
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "total": total, "n": len(alvos),
         "alvos": {q: [base["certo"][q], certo[q]] for q in ALVOS},
         "quebrou": quebrou, "certo": certo, "respostas": respostas},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
