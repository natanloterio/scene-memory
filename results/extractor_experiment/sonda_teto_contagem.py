#!/usr/bin/env python3
"""O TETO da contagem — quanto do que falta e' sequer alcancavel.

Cinco intervencoes, quatro nulas ou negativas, uma paga +3. O compromisso
registrado em 3e20f58 era este: na quinta falha, parar de propor conserto e
medir o teto. Este repositorio tem o precedente exato de nao fazer isso — o loop
melhoria-leitor perseguiu por 16 ciclos uma meta acima do proprio teto auditado.

TRES DEGRAUS, as mesmas 113 perguntas de contagem, o mesmo corretor:

  1. sistema      extracao + top-10 + orcamento + leitor v2        (56%, medido)
  2. TEXTO CRU    o texto BRUTO das sessoes que contem a resposta,
                  sem extracao e sem corte, leitor v2
  3. + RACIOCINIO o mesmo, com think=True

  1 -> 2  o que a extracao e a busca custam
  2 -> 3  o que o orcamento de raciocinio custa
  100 - 3 o que sobra: pergunta ambigua, gabarito ruim, ou limite da tarefa

O degrau 2 e' generoso de proposito: entrega a evidencia perfeita, sem perda de
extracao e sem competicao de orcamento. E' um teto, nao uma proposta.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_teto_contagem.py
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
TOKENS = 2048
# O braco COM RACIOCINIO precisa de orcamento proprio: com 2048 o modelo gastou
# tudo pensando e 49 de 113 respostas sairam SEM a linha ANSWER — o parse caiu
# para a resposta inteira e o corretor recebeu rascunho. Nao e' "raciocinio
# custa 15", e' medicao quebrada. Guardado, nao relaxado: o numero de respostas
# sem ANSWER continua sendo impresso e um braco com muitas nao vale.
TOKENS_PENSANDO = 8192
CHARS_MAX = 120000        # teto de contexto; quanto foi cortado e' reportado


def cliente(tokens: int, pensar: bool):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = pensar
    return cli


def main() -> None:
    exemplos, notas, cru = carregar()
    alvos = [q for q, n in notas.items() if n["categoria"] == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    memorias, cortados = {}, 0
    for qid in alvos:
        sids = set(cru[qid].get("answer_session_ids", []))
        texto = "\n\n".join(u.text for u in exemplos[qid].units
                            if u.session_id in sids)
        if len(texto) > CHARS_MAX:
            cortados += 1
            texto = texto[:CHARS_MAX]
        memorias[qid] = texto
    qids = sorted(memorias)
    vazias = [q for q in qids if not memorias[q].strip()]
    print(f"{CATEGORIA}: {len(qids)} perguntas de contagem")
    print(f"  palavras do texto CRU das sessoes de evidencia: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")
    if cortados:
        print(f"  {cortados} textos cortados em {CHARS_MAX} caracteres")
    if vazias:
        print(f"  {len(vazias)} perguntas sem sessao de evidencia declarada "
              f"(memoria vazia — sao as de abstencao)")

    local = threading.local()

    def _cli(pensar):
        nome = "cp" if pensar else "cs"
        if not hasattr(local, nome):
            setattr(local, nome, cliente(TOKENS_PENSANDO if pensar else TOKENS, pensar))
        return getattr(local, nome)

    saida = {}
    for nome, pensar in (("texto_cru", False), ("texto_cru_pensando", True)):
        with ThreadPoolExecutor(12) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memorias[q], str(exemplos[q].query),
                                      _cli(pensar), SYSTEM_ENUMERAR_V2), qids))
        respostas = [extrair_resposta(b)[0] for b in brutas]
        sem_linha = sum(1 for b in brutas if not extrair_resposta(b)[1])
        with ThreadPoolExecutor(12) as pool:
            avaliadas = list(pool.map(
                lambda t: L.corrigir(str(exemplos[t[0]].query),
                                     str(exemplos[t[0]].gold_answer), t[1],
                                     _cli(False)),
                list(zip(qids, respostas))))
        saida[nome] = {"certo": {q: (a is True) for q, a in zip(qids, avaliadas)},
                       "respostas": dict(zip(qids, respostas)),
                       "sem_linha_answer": sem_linha}
        if sem_linha:
            print(f"  AVISO {nome}: {sem_linha} sem a linha ANSWER")

    sistema = json.loads((HERE / "resultados_enumerar_v2.json").read_text(
        encoding="utf-8"))["enumerar"]["certo"]
    n = len(qids)
    s = sum(sistema[q] for q in qids if q in sistema)
    a = sum(saida["texto_cru"]["certo"][q] for q in qids)
    b = sum(saida["texto_cru_pensando"]["certo"][q] for q in qids)

    print(f"\n  {'degrau':<34}{'acerto':>14}")
    print(f"  {'1. sistema (extracao + busca + v2)':<34}{s:>4}/{n} = {s/n:>4.0%}")
    print(f"  {'2. texto CRU das sessoes de ouro':<34}{a:>4}/{n} = {a/n:>4.0%}"
          f"   {a - s:+d}")
    print(f"  {'3. o mesmo, com raciocinio':<34}{b:>4}/{n} = {b/n:>4.0%}"
          f"   {b - a:+d}")
    print(f"\n  extracao + busca custam   {a - s:+d} perguntas")
    print(f"  raciocinio custa          {b - a:+d} perguntas")
    print(f"  sobra fora de alcance     {n - b} perguntas = {(n - b)/n:.0%} "
          f"— pergunta ambigua, gabarito ruim, ou limite da tarefa")
    if b > s:
        print(f"\n  o sistema esta' em {s/b:.0%} do teto medido")

    destino = HERE / "resultados_teto_contagem.json"
    destino.write_text(json.dumps(
        {"n": n, "sistema": s, "texto_cru": a, "com_raciocinio": b, **saida,
         "matcher_teto": sum(match(saida["texto_cru_pensando"]["respostas"][q],
                                   str(exemplos[q].gold_answer))
                             for q in qids) / n},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
