#!/usr/bin/env python3
"""A data do EVENTO em cima da data da SESSAO — uma variavel so' sobre 105373a.

O braco anterior pregou em cada linha a data da sessao: quando aquilo foi DITO.
Temporal foi 41% -> 65%; multi-sessao caiu 54% -> 47%. Este braco e' identico
aquele MAIS a data em que o evento aconteceu, anexada ao qualifier de tempo:

    user visited: museum [time: last month]
    user visited: museum [time: last month (2022-10)]

A comparacao primaria e' contra o braco da data da sessao, nao contra o
controle — entre os dois so' muda a data do evento.

A ALAVANCA E' PEQUENA E ISSO FOI DECLARADO ANTES (previsao_datas_evento.json):
11,5% das linhas tem qualifier de tempo e metade resolve, entao 6,1% das linhas
recebem uma data de evento. Resultado parado NAO falsifica a ideia; so'
resultado negativo fala contra ela.

Uso: .../sonda_datas_evento.py [categoria]
"""
from __future__ import annotations

import importlib
import json
import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_datas import CONTA_DE_DIAS, K, ORCAMENTO, linhas_com_origem  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

CATEGORIA = "temporal-reasoning"
MODELO = "vertex:gemini-3-flash-preview"
QUAL_TEMPO = re.compile(r"\[time: ([^\]]+)\]")
DATAS_EVENTO = json.loads((HERE / "datas_de_evento.json").read_text(encoding="utf-8"))


def anotar(linha: str, dia_da_sessao: str) -> tuple[str, int]:
    """A linha com a data do evento no qualifier, e quantos foram anotados."""
    anotados = 0

    def _troca(m):
        nonlocal anotados
        valor = m.group(1)
        data = DATAS_EVENTO.get(f"{valor.strip().lower()}|{dia_da_sessao}")
        if not data:
            return m.group(0)
        anotados += 1
        return f"[time: {valor} ({data})]"

    return QUAL_TEMPO.sub(_troca, linha), anotados


def main() -> None:
    categoria = sys.argv[1] if len(sys.argv) > 1 else CATEGORIA
    exemplos, notas, cru = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    alvos = [q for q, n in notas.items() if n["categoria"] == categoria]
    print(f"{categoria}: {len(alvos)} perguntas, k={K}, orcamento={ORCAMENTO}\n")

    memorias, anotadas, linhas_tot = {}, 0, 0
    for qid in alvos:
        pares = linhas_com_origem(exemplos[qid], K, cli, mod, diretorio)
        if pares is None:
            continue
        datas = cru[qid].get("haystack_dates") or []
        if len(datas) != len(exemplos[qid].units):
            continue
        linhas = [linha for _, linha in pares]
        idx = C.selecionar_idx(linhas, str(exemplos[qid].query), ORCAMENTO)
        hoje = str(cru[qid].get("question_date", "")).split(" (")[0]
        saida = [f"Today: {hoje}"]
        for i in idx:
            dia = datas[pares[i][0].ts].split(" (")[0]
            linha, n = anotar(linhas[i], dia.replace("/", "-"))
            anotadas += n
            linhas_tot += 1
            saida.append(f"[{dia}] {linha}")
        memorias[qid] = "\n".join(saida)

    print(f"  linhas com data de EVENTO anexada: {anotadas} de {linhas_tot} "
          f"= {anotadas/max(linhas_tot,1):.1%}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    qids = sorted(memorias)
    with ThreadPoolExecutor(16) as pool:
        respostas = list(pool.map(
            lambda q: responder(memorias[q], str(exemplos[q].query), _cli()), qids))
    with ThreadPoolExecutor(16) as pool:
        avaliadas = list(pool.map(
            lambda t: corrigir(str(exemplos[t[0]].query),
                               str(exemplos[t[0]].gold_answer), t[1], _cli()),
            list(zip(qids, respostas))))

    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}
    resp = dict(zip(qids, respostas))
    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{categoria}|k={K}|{ORCAMENTO}"]["por_pergunta"]
    sessao = json.loads((HERE / f"resultados_sonda_datas_{categoria}.json").read_text(
        encoding="utf-8"))["por_pergunta"]

    def linha(nome, ids):
        c = sum(controle[q] for q in ids if q in controle)
        s = sum(sessao[q] for q in ids if q in sessao)
        e = sum(certo[q] for q in ids)
        return (f"  {nome:<30} sem data {c:>3} = {c/len(ids):>4.0%}   "
                f"data da sessao {s:>3} = {s/len(ids):>4.0%}   "
                f"+ data do evento {e:>3} = {e/len(ids):>4.0%}   "
                f"vs sessao {e - s:+d}")

    conta = [q for q in qids if CONTA_DE_DIAS.search(str(exemplos[q].query))]
    print()
    print(linha(f"PRIMARIA: as {len(qids)}", qids))
    print(linha("conta de dias/semanas/meses", conta))
    print(linha("demais", [q for q in qids if q not in conta]))
    print(f"\n  palavras por memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")

    ganhou = sorted(q for q in qids if certo[q] and not sessao.get(q))
    perdeu = sorted(q for q in qids if not certo[q] and sessao.get(q))
    print(f"\n  contra o braco da sessao: ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    print(f"    ganhou: {ganhou}")
    print(f"    perdeu: {perdeu}")

    destino = HERE / f"resultados_sonda_evento_{categoria}.json"
    destino.write_text(json.dumps(
        {"categoria": categoria, "k": K, "orcamento": ORCAMENTO,
         "linhas_anotadas": anotadas, "linhas_total": linhas_tot,
         "por_pergunta": certo, "respostas": resp,
         "matcher": sum(match(resp[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
