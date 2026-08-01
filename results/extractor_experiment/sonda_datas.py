#!/usr/bin/env python3
"""A memoria guarda "recent" onde havia uma data. Dar a data destrava temporal?

`scene_memory/datasets/lme.py:46` grava `ts=session_idx` — a POSICAO da sessao,
nao a data dela. `haystack_dates` e `question_date` estao no arquivo bruto das
500 perguntas e nao sao lidos em lugar nenhum. O extrator recebe so
`role: content`, entao copia a expressao relativa do texto:

    user visited: Science Museum [time: recent]      ouro: 5 (meses)
    resposta do leitor: 'recent'

Esta sonda testa a ancora SEM re-extrair nada: as mesmas linhas de fato, na
mesma ordem, com o mesmo orcamento de 2000 palavras de texto de fato — cada
linha ganha o prefixo `[AAAA/MM/DD]` da sessao de onde veio, e a memoria comeca
com `Today: <question_date>`.

UMA VARIAVEL SO'. `render()` e' um map por fato, sem agrupamento entre fatos:
renderizar por unidade devolve as MESMAS linhas na MESMA ordem que renderizar
tudo junto, entao rastrear a origem de cada linha nao muda o controle. A
selecao por orcamento roda sobre as linhas cruas nos dois bracos.

O braco de controle nao gasta chamada: e' a celula `k=10|2000` ja medida em
d30d723, lida do cache.

Previsao registrada ANTES em `previsao_datas.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_datas.py [categoria]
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
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

CATEGORIA = "temporal-reasoning"
K, ORCAMENTO = 10, 2000
MODELO = "vertex:gemini-3-flash-preview"
# Rotulo grosseiro: as que pedem conta de dias/semanas/meses. NAO e' o mesmo que
# "precisa de data" — "o que fiz na quarta de dois meses atras" tambem precisa e
# nao casa aqui. Por isso a metrica primaria e' a categoria inteira.
CONTA_DE_DIAS = re.compile(r"how (many|long)\b.*\b(day|days|week|weeks|month|months|year|years)\b",
                           re.I)


def linhas_com_origem(exemplo, k, cli, mod, diretorio):
    """[(unidade, linha)] antes de qualquer corte, ou None se faltar cache.

    Mesma montagem de `varredura_k.linhas_de` — os fatos da uniao v1+v5, os
    aparados de borda que o aterramento tinha rejeitado, e as celulas de tabela
    convertidas por codigo — so' que carregando de qual unidade veio cada linha.
    """
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    pares: list[tuple] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM, mod.build_user)
        if not arquivo.exists():
            return None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        fatos = [Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                 for f in bruto["facts"]]
        for item, motivo in bruto["rejected"]:
            if motivo != "quote not found verbatim in the source":
                continue
            res = aparar(str(item.get("quote", "")), fonte, str(item.get("object", "")))
            if not res:
                continue
            janela, posicao = res
            fatos.append(Extracted(
                speaker="", subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")),
                object=str(item.get("object", "")), quote=janela,
                start=posicao, end=posicao + len(janela), qualifiers=()))
        if fatos:
            pares += [(unidade, linha) for linha in render(fatos).split("\n")]
    for unidade in top:
        pares += [(unidade, f"{s} {r}: {o}")
                  for s, r, o, _ in triplas(unidade.text[:24000])]
    return pares


def main() -> None:
    categoria = sys.argv[1] if len(sys.argv) > 1 else CATEGORIA
    exemplos, notas, cru = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    alvos = [q for q, n in notas.items() if n["categoria"] == categoria]
    print(f"{categoria}: {len(alvos)} perguntas, k={K}, orcamento={ORCAMENTO}\n")

    memorias, sem_data, sem_cache = {}, 0, 0
    for qid in alvos:
        pares = linhas_com_origem(exemplos[qid], K, cli, mod, diretorio)
        if pares is None:
            sem_cache += 1
            continue
        datas = cru[qid].get("haystack_dates") or []
        if len(datas) != len(exemplos[qid].units):
            sem_data += 1
            continue
        linhas = [linha for _, linha in pares]
        # a selecao roda sobre as linhas CRUAS — identica ao controle
        idx = C.selecionar_idx(linhas, str(exemplos[qid].query), ORCAMENTO)
        hoje = str(cru[qid].get("question_date", "")).split(" (")[0]
        memorias[qid] = "\n".join(
            [f"Today: {hoje}"]
            + [f"[{datas[pares[i][0].ts].split(' (')[0]}] {linhas[i]}" for i in idx])
    if sem_cache or sem_data:
        print(f"  AVISO: {sem_cache} sem extracao completa, {sem_data} sem datas "
              f"alinhadas — fora da conta\n")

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

    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{categoria}|k={K}|{ORCAMENTO}"]["por_pergunta"]
    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}
    resp = dict(zip(qids, respostas))

    def linha(nome, ids):
        c = sum(controle[q] for q in ids if q in controle)
        t = sum(certo[q] for q in ids)
        return (f"  {nome:<34} controle {c:>3}/{len(ids)} = {c/len(ids):>4.0%}"
                f"   com data {t:>3}/{len(ids)} = {t/len(ids):>4.0%}"
                f"   {t - c:+d}")

    conta = [q for q in qids if CONTA_DE_DIAS.search(str(exemplos[q].query))]
    demais = [q for q in qids if q not in conta]
    print(linha("PRIMARIA: a categoria inteira", qids))
    print(linha(f"conta de dias/semanas/meses", conta))
    print(linha("demais", demais))
    pal = statistics.mean(len(memorias[q].split()) for q in qids)
    print(f"\n  palavras por memoria: {pal:.0f} (controle: 1992)")

    ganhou = sorted(q for q in qids if certo[q] and not controle.get(q))
    perdeu = sorted(q for q in qids if not certo[q] and controle.get(q))
    print(f"\n  ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    print(f"  ganhou: {ganhou}")
    print(f"  perdeu: {perdeu}")

    marcado = "0bc8ad92"
    if marcado in resp:
        print(f"\n  CASO MARCADO {marcado} (previsto: deixa de responder 'recent')")
        print(f"    ouro    : {str(exemplos[marcado].gold_answer)[:80]}")
        print(f"    resposta: {resp[marcado][:160]!r}   certo={certo[marcado]}")

    destino = HERE / f"resultados_sonda_datas_{categoria}.json"
    destino.write_text(json.dumps(
        {"categoria": categoria, "k": K, "orcamento": ORCAMENTO,
         "palavras": round(pal),
         "por_pergunta": certo,
         "respostas": resp,
         "matcher": sum(match(resp[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
