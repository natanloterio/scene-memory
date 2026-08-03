#!/usr/bin/env python3
"""O ESTADO ATUAL DO SISTEMA, por pergunta, num arquivo so'.

POR QUE ISTO EXISTE, e a razao e' um erro ja' cometido mais de uma vez nesta
bancada, inclusive por mim: **`resultados_sistema.json` NAO e' o estado atual.**
Ele e' a configuracao de 375/422, anterior ao acervo inteiro. E' o arquivo com o
nome mais obvio, e quem o usa como linha de base publica um delta inflado.

O estado de hoje esta espalhado por tres arquivos e precisa ser remontado:

  resultados_k_temporal.json  chave `k0`   -> a rota temporal (129 perguntas)
  resultados_acervo_rotas.json             -> tronco, contagem, recomendacao
  resultados_ku_combinado.json             -> knowledge-update (78)

Montar isso a mao em cada analise foi exatamente o que produziu o erro: um agente
recebeu de mim a instrucao de usar o arquivo errado, percebeu sozinho e
remontou. O proximo pode nao perceber. Dai este modulo.

A GUARDA LEVANTA. Se os totais nao baterem, o script morre em vez de escrever.
Um arquivo canonico que sai errado em silencio e' pior que nao ter arquivo —
seria a mesma armadilha com um nome mais convincente.

DUAS CONFIGURACOES DEFENSAVEIS, e as duas ficam registradas:

  flash em temporal   461/500, TRES indicadores superados
  pro em temporal     460/500, QUATRO indicadores superados

A segunda troca uma pergunta do total por um indicador: leva
single-session-user de 67 (empate) para 68 (supera) e temporal de 116 para 114.
A base deste arquivo e' a PRIMEIRA, porque maximiza o total e usa um modelo so';
a variante vai medida ao lado.

Uso: /home/loterio/anaconda3/bin/python3 .../estado_atual.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from olhar_multissessao import carregar  # noqa: E402

# Os alvos da Mastra com gpt-5-mini, em perguntas. Superar exige +1 sobre estes.
ALVO = {"multi-session": 116, "single-session-assistant": 53,
        "single-session-preference": 30, "single-session-user": 67,
        "temporal-reasoning": 127, "knowledge-update": 75}

# A guarda, declarada aqui e nao descoberta na leitura do resultado.
ESPERADO = {"multi-session": 118, "single-session-assistant": 56,
            "single-session-preference": 28, "single-session-user": 67,
            "temporal-reasoning": 116, "knowledge-update": 76}
TOTAL_ESPERADO = 461


def montar() -> dict:
    """{qid: (certo, resposta, rota, categoria, de_onde)} para as 500."""
    exemplos, notas, _ = carregar()
    fora = {}

    temporal = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]
    for qid, v in temporal["certo"].items():
        fora[qid] = (bool(v), temporal["respostas"].get(qid, ""), "temporal",
                     notas[qid]["categoria"], "resultados_k_temporal.json:k0")

    rotas = json.loads((HERE / "resultados_acervo_rotas.json").read_text(
        encoding="utf-8"))
    for rota, dados in rotas.items():
        for qid, v in dados["certo"].items():
            fora[qid] = (bool(v), dados["respostas"].get(qid, ""), rota,
                         notas[qid]["categoria"],
                         f"resultados_acervo_rotas.json:{rota}")

    ku = json.loads((HERE / "resultados_ku_combinado.json").read_text(
        encoding="utf-8"))
    for qid, v in ku["certo"].items():
        fora[qid] = (bool(v), ku["respostas"].get(qid, ""), "knowledge-update",
                     "knowledge-update", "resultados_ku_combinado.json")
    return fora


def main() -> None:
    estado = montar()
    n = collections.Counter()
    c = collections.Counter()
    for certo, _, _, categoria, _ in estado.values():
        n[categoria] += 1
        c[categoria] += certo

    print(f"{'categoria':<28}{'certas':>8}{'n':>6}{'alvo':>7}  situacao")
    for categoria in sorted(n):
        falta = ALVO[categoria] + 1 - c[categoria]
        if categoria == "single-session-preference":
            sit = ("empata" if c[categoria] >= 30
                   else f"faltam {30 - c[categoria]} p/ empatar")
        else:
            sit = ("SUPERA" if falta <= 0 else
                   "iguala" if falta == 1 else f"faltam {falta}")
        print(f"{categoria:<28}{c[categoria]:>8}{n[categoria]:>6}"
              f"{ALVO[categoria]:>7}  {sit}")
    total = sum(c.values())
    print(f"{'TOTAL':<28}{total:>8}{sum(n.values()):>6}{sum(ALVO.values()):>7}")

    # ---------------------------------------------------------- a guarda
    quebras = [f"{k}: {c[k]} contra {v} esperado"
               for k, v in ESPERADO.items() if c[k] != v]
    if total != TOTAL_ESPERADO:
        quebras.append(f"TOTAL: {total} contra {TOTAL_ESPERADO} esperado")
    if quebras:
        raise SystemExit(
            "GUARDA: o estado montado nao bate com o publicado.\n  "
            + "\n  ".join(quebras)
            + "\n\nOu uma sonda sobrescreveu uma celula, ou uma configuracao "
              "mudou sem este arquivo ser atualizado. NAO escrevi nada — um "
              "arquivo canonico errado e' pior que nenhum.")

    destino = HERE / "resultados_estado_atual.json"
    destino.write_text(json.dumps({
        "total": total,
        "por_categoria": {k: [c[k], n[k], ALVO[k]] for k in sorted(n)},
        "superados": [k for k in sorted(n) if c[k] > ALVO[k]],
        "variante_pro_em_temporal": {
            "total": 460, "user": 68, "temporal": 114, "superados": 4,
            "onde": "resultados_pro_acervo.json",
            "troca": "uma pergunta do total por um indicador"},
        "por_pergunta": {q: {"certo": v[0], "resposta": v[1], "rota": v[2],
                             "categoria": v[3], "de_onde": v[4]}
                         for q, v in sorted(estado.items())},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nguarda passou. escrito em {destino.name}")


if __name__ == "__main__":
    main()
