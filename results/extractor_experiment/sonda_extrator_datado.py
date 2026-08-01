#!/usr/bin/env python3
"""Le qualquer uma das tres memorias novas e compara com os bracos ja medidos.

  --fonte=sorteio2        prompt ANTIGO, segundo sorteio. E' o PISO DE RUIDO:
                          a distancia dele para o controle e' o quanto o
                          extrator varia sozinho, sem nenhuma mudanca.
  --fonte=datado          extrator com a data da conversa no pedido, escrevendo
                          [when: AAAA-MM] no proprio fato. Sem data nenhuma na
                          renderizacao.
  --fonte=datado+sessao   o mesmo, mais o prefixo da data da sessao e o "Today:"
                          do braco de 105373a.

Nada disto gasta chamada de extracao: le o cache que extrair_datado.py e
extrair_sorteio2.py encheram. Pergunta sem cache completo fica de fora e o
script DIZ quantas.

REGRA DE LEITURA, combinada antes de rodar: um efeito menor que a distancia
entre o controle e o sorteio2 nao afirma nada — e sorteio, nao data.

Uso: .../sonda_extrator_datado.py --fonte=datado [categoria]
"""
from __future__ import annotations

import importlib
import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import extract_datado as DATADO  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_datas import CONTA_DE_DIAS, K, ORCAMENTO, linhas_com_origem  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CACHE_SORTEIO2 = HERE / "cache-extract_uniao-sorteio2-vertex_gemini-3-flash-preview"
CACHE_DATADO = HERE / "cache-extract_datado-vertex_gemini-3-flash-preview"


def linhas_datadas(exemplo, k, cli, datas):
    """[(unidade, linha)] do cache do extrator datado, ou None se faltar.

    Mesma montagem dos outros bracos — fatos, aparados de borda e celulas de
    tabela — para que a unica diferenca seja de onde vieram os fatos.
    """
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    pares = []
    for unidade in top:
        if unidade.ts >= len(datas):
            return None
        dia = datas[unidade.ts].split(" (")[0].replace("/", "-")
        arquivo = DATADO.caminho_datado(CACHE_DATADO, exemplo.id, unidade, cli, dia)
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
    fonte = next((a.split("=", 1)[1] for a in sys.argv[1:]
                  if a.startswith("--fonte=")), "datado")
    categoria = next((a for a in sys.argv[1:] if not a.startswith("--")),
                     "temporal-reasoning")
    exemplos, notas, cru = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")

    alvos = [q for q, n in notas.items() if n["categoria"] == categoria]
    print(f"{categoria}: {len(alvos)} perguntas, fonte={fonte}, k={K}, "
          f"orcamento={ORCAMENTO}\n")

    memorias, faltando, com_when = {}, 0, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        datas = cru[qid].get("haystack_dates") or []
        if len(datas) != len(exemplo.units):
            faltando += 1
            continue
        if fonte == "sorteio2":
            pares = linhas_com_origem(exemplo, K, cli, mod, CACHE_SORTEIO2)
        else:
            pares = linhas_datadas(exemplo, K, cli, datas)
        if pares is None:
            faltando += 1
            continue
        linhas = [linha for _, linha in pares]
        idx = C.selecionar_idx(linhas, str(exemplo.query), ORCAMENTO)
        com_when += sum("[when: " in linhas[i] for i in idx)
        if fonte == "datado+sessao":
            hoje = str(cru[qid].get("question_date", "")).split(" (")[0]
            memorias[qid] = "\n".join(
                [f"Today: {hoje}"]
                + [f"[{datas[pares[i][0].ts].split(' (')[0]}] {linhas[i]}" for i in idx])
        else:
            memorias[qid] = "\n".join(linhas[i] for i in idx)

    if faltando:
        print(f"  AVISO: {faltando} perguntas sem cache completo, fora da conta")
    qids = sorted(memorias)
    linhas_tot = sum(len(memorias[q].split("\n")) for q in qids)
    print(f"  linhas com [when: ...]: {com_when} de {linhas_tot} "
          f"= {com_when/max(linhas_tot,1):.1%}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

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
    caminho_sessao = HERE / f"resultados_sonda_datas_{categoria}.json"
    sessao = (json.loads(caminho_sessao.read_text(encoding="utf-8"))["por_pergunta"]
              if caminho_sessao.exists() else {})

    def linha(nome, ids):
        c = sum(controle[q] for q in ids if q in controle)
        s = sum(sessao[q] for q in ids if q in sessao)
        e = sum(certo[q] for q in ids)
        return (f"  {nome:<30} controle {c:>3} = {c/len(ids):>4.0%}   "
                f"data da sessao {s:>3} = {s/len(ids):>4.0%}   "
                f"{fonte} {e:>3} = {e/len(ids):>4.0%}   vs controle {e - c:+d}")

    conta = [q for q in qids if CONTA_DE_DIAS.search(str(exemplos[q].query))]
    print()
    print(linha(f"PRIMARIA: as {len(qids)}", qids))
    print(linha("conta de dias/semanas/meses", conta))
    print(linha("demais", [q for q in qids if q not in conta]))
    print(f"\n  palavras por memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")

    destino = HERE / f"resultados_{fonte.replace('+','_')}_{categoria}.json"
    destino.write_text(json.dumps(
        {"categoria": categoria, "fonte": fonte, "k": K, "orcamento": ORCAMENTO,
         "linhas_com_when": com_when, "linhas_total": linhas_tot,
         "por_pergunta": certo, "respostas": resp,
         "matcher": sum(match(resp[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
