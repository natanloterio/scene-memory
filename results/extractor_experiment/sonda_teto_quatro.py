#!/usr/bin/env python3
"""O TETO das quatro categorias que nao tem um.

So' a contagem tem teto medido — 82%, com o texto cru das sessoes de ouro e
raciocinio ligado (sonda_teto_contagem.py). Temporal, single-session-user,
single-session-assistant e single-session-preference nao tem, e sem teto nao
existe meta honesta para elas. Este repositorio tem o precedente exato do custo
disso: o loop melhoria-leitor perseguiu por 16 ciclos uma meta acima do proprio
teto auditado.

A RECEITA E' A DE `sonda_teto_contagem.py`: memoria = texto CRU das sessoes que
contem a resposta, sem extracao e sem corte de orcamento; leitor; dois bracos,
um deles com think=True. Tres desvios, todos declarados ANTES em
`previsao_teto_quatro.json`:

  D1  o leitor e' o SYSTEM do projeto, nao o SYSTEM_ENUMERAR_V2 da contagem. Um
      teto tem que limitar o sistema DE HOJE daquela categoria, e enumerar v2 e'
      um desvio de multi-sessao. A sonda de contagem usou o leitor da propria
      categoria pela mesma razao.
  D2  so' em temporal, cada sessao entra com [AAAA/MM/DD] e a memoria comeca com
      "Today: <question_date>" — identico ao render de hoje (sonda_datas.py).
      O sistema de hoje em temporal JA' entrega as datas; texto cru sem data
      carrega MENOS informacao que o sistema, e teto abaixo do sistema nao e'
      teto, e' braco quebrado.
  D3  2048/8192 tokens de saida contra 256 do benchmark completo. Confundimento
      declarado: "teto menos hoje" nao e' puramente evidencia.

GUARDA DE SAIDA. Sem linha ANSWER para contar (D1), a licao das 49 respostas sem
ANSWER vira: respostas vazias, respostas acima de 60 palavras (rascunho de
raciocinio no lugar do valor) e corretor sem parse. Braco com mais de 15% de
respostas longas NAO vale como teto.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_teto_quatro.py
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

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIAS = ("temporal-reasoning", "single-session-user",
              "single-session-assistant", "single-session-preference")
COM_DATA = ("temporal-reasoning",)          # D2
TOKENS = 2048
TOKENS_PENSANDO = 8192
CHARS_MAX = 120000        # teto de contexto; quanto foi cortado e' reportado
PALAVRAS_LONGA = 60       # acima disto a resposta e' suspeita de rascunho
FRACAO_LONGA_MAX = 0.15   # barra declarada antes: braco acima disto nao vale

# acerto de hoje, declarado ANTES na previsao
HOJE = {
    "temporal-reasoning": ("resultados_datado_sessao_temporal-reasoning.json",
                           "por_pergunta"),
    "single-session-user": ("resultados_benchmark_completo.json", None),
    "single-session-assistant": ("resultados_benchmark_completo.json", None),
    "single-session-preference": ("resultados_benchmark_completo.json", None),
}


def cliente(tokens: int, pensar: bool):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = pensar
    return cli


def memoria_de(exemplo, cru_item, com_data: bool) -> str:
    """O texto CRU das sessoes de ouro. Com data, so' se a categoria pedir."""
    sids = set(cru_item.get("answer_session_ids", []))
    datas = cru_item.get("haystack_dates") or []
    alinhadas = len(datas) == len(exemplo.units)
    blocos = []
    for unidade in exemplo.units:
        if unidade.session_id not in sids:
            continue
        if com_data and alinhadas:
            blocos.append(f"[{datas[unidade.ts].split(' (')[0]}]\n{unidade.text}")
        else:
            blocos.append(unidade.text)
    texto = "\n\n".join(blocos)
    if com_data and alinhadas:
        hoje = str(cru_item.get("question_date", "")).split(" (")[0]
        texto = f"Today: {hoje}\n\n{texto}"
    return texto


def hoje_de(categoria: str, notas: dict) -> dict:
    arquivo, chave = HOJE[categoria]
    dados = json.loads((HERE / arquivo).read_text(encoding="utf-8"))
    if chave:
        return {q: bool(v) for q, v in dados[chave].items()}
    return {r["id"]: bool(r["certo_corretor"]) for r in dados
            if r["categoria"] == categoria}


def main() -> None:
    exemplos, notas, cru = carregar()
    local = threading.local()

    def _cli(pensar):
        nome = "cp" if pensar else "cs"
        if not hasattr(local, nome):
            setattr(local, nome,
                    cliente(TOKENS_PENSANDO if pensar else TOKENS, pensar))
        return getattr(local, nome)

    saida = {}
    for categoria in CATEGORIAS:
        alvos = [q for q, n in notas.items() if n["categoria"] == categoria]
        com_data = categoria in COM_DATA
        memorias, cortados, vazias = {}, 0, 0
        for qid in alvos:
            texto = memoria_de(exemplos[qid], cru[qid], com_data)
            if len(texto) > CHARS_MAX:
                cortados += 1
                texto = texto[:CHARS_MAX]
            if not texto.strip():
                vazias += 1
            memorias[qid] = texto
        qids = sorted(memorias)
        pal = statistics.mean(len(memorias[q].split()) for q in qids)
        print(f"\n{categoria}: {len(qids)} perguntas"
              f"{' (com data, D2)' if com_data else ''}")
        print(f"  palavras do texto CRU das sessoes de evidencia: {pal:.0f}")
        if cortados:
            print(f"  {cortados} textos cortados em {CHARS_MAX} caracteres")
        if vazias:
            print(f"  {vazias} memorias vazias")

        bracos = {}
        for nome, pensar in (("cru", False), ("cru_pensando", True)):
            with ThreadPoolExecutor(12) as pool:
                respostas = list(pool.map(
                    lambda q: L.responder(memorias[q], str(exemplos[q].query),
                                          _cli(pensar), SYSTEM_PROJETO), qids))
            respostas = [(r or "").strip() for r in respostas]
            with ThreadPoolExecutor(12) as pool:
                avaliadas = list(pool.map(
                    lambda t: L.corrigir(str(exemplos[t[0]].query),
                                         str(exemplos[t[0]].gold_answer), t[1],
                                         _cli(False)),
                    list(zip(qids, respostas))))
            n_vazias = sum(1 for r in respostas if not r)
            n_longas = sum(1 for r in respostas
                           if len(r.split()) > PALAVRAS_LONGA)
            n_sem_nota = sum(1 for a in avaliadas if a is None)
            certo = {q: (a is True) for q, a in zip(qids, avaliadas)}
            casador = {q: bool(match(r, str(exemplos[q].gold_answer)))
                       for q, r in zip(qids, respostas)}
            bracos[nome] = {
                "certo": certo,
                "matcher": casador,
                "respostas": dict(zip(qids, respostas)),
                "vazias": n_vazias,
                "longas": n_longas,
                "fracao_longas": n_longas / len(qids),
                "sem_nota_do_corretor": n_sem_nota,
                "palavras_saida": statistics.mean(len(r.split()) for r in respostas),
            }
            aviso = "  ATENCAO: acima da barra de 15%" if n_longas / len(qids) > FRACAO_LONGA_MAX else ""
            print(f"  guarda {nome:<13} vazias {n_vazias}, "
                  f"longas(>{PALAVRAS_LONGA} palavras) {n_longas} "
                  f"= {n_longas/len(qids):.0%}, sem nota {n_sem_nota}{aviso}")

        hoje = hoje_de(categoria, notas)
        n = len(qids)
        h = sum(hoje.get(q, False) for q in qids)
        a = sum(bracos["cru"]["certo"][q] for q in qids)
        b = sum(bracos["cru_pensando"]["certo"][q] for q in qids)
        ma = sum(bracos["cru"]["matcher"][q] for q in qids)
        mb = sum(bracos["cru_pensando"]["matcher"][q] for q in qids)
        print(f"  {'hoje (sistema)':<28}{h:>4}/{n} = {h/n:>4.0%}")
        print(f"  {'texto CRU das sessoes':<28}{a:>4}/{n} = {a/n:>4.0%}"
              f"   {a - h:+d}     matcher {ma/n:.0%}")
        print(f"  {'o mesmo, com raciocinio':<28}{b:>4}/{n} = {b/n:>4.0%}"
              f"   {b - a:+d}     matcher {mb/n:.0%}")
        print(f"  TETO {b/n:.0%}   fora de alcance {n - b} perguntas "
              f"= {(n - b)/n:.0%}")
        if b < h:
            print("  BARRA DE VALIDADE ROMPIDA: teto abaixo do sistema de hoje "
                  "— braco invalido para esta categoria")

        saida[categoria] = {
            "n": n, "hoje": h, "cru": a, "com_raciocinio": b,
            "matcher_cru": ma, "matcher_com_raciocinio": mb,
            "palavras_memoria": round(pal), "cortados": cortados,
            "memorias_vazias": vazias,
            "hoje_por_pergunta": {q: hoje.get(q, False) for q in qids},
            **{k: v for k, v in bracos.items()},
        }

    destino = HERE / "resultados_teto_quatro.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
