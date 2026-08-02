#!/usr/bin/env python3
"""A rota de KNOWLEDGE-UPDATE, em codigo — a peca que faltava para as 500.

`sistema.py` reconstroi as 422 nao-KU e reproduz o publicado pergunta a pergunta.
As 78 de KU ficaram de fora porque a rota delas e' outra coisa: memoria HIBRIDA,
fatos datados mais texto cru, medida em ad120a5 (+23) e 463fe7b (+5) — e, como
todos os bracos daquele trecho, publicada sem codigo.

O QUE ESTA' RECONSTRUIDO, da especificacao commitada:

  previsao_ku_fatos.json  "Extracao uniao v1+v5 no top-10, render com a data da
                           sessao em cada linha e 'Today:' no topo. Leitor do
                           projeto com raciocinio."
  previsao_hibrido.json   "Memoria = fatos datados (2000 palavras) + '---' +
                           texto cru do top-k de hoje."

O QUE ISTO NAO E'. Nao e' uma rota por FORMA. Nao existe gatilho de forma para
"qual e' a versao atual deste fato" — a pergunta de KU e' textualmente
indistinguivel de uma de sessao unica —, e a memoria hibrida DESTROI a contagem
(-13, medido em 463fe7b). Entao esta rota so' roda porque alguem disse que a
pergunta e' de KU, e os 69/78 dela sao numero de ENVELOPE. Enquanto for assim, o
total de 500 nao e' comparavel com um sistema que nao ve a categoria, e essa
ressalva vai junto do numero, sempre.

BARRA: 69/78 pelo corretor oficial. Abaixo disso a reconstrucao errou a receita.

Uso: /home/loterio/anaconda3/bin/python3 .../sistema_ku.py [--verificar]
"""
from __future__ import annotations

import importlib
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.reader.clients import request_fingerprint  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
K_FATOS = 10
K_CRU = 5
ORCAMENTO = 2000
TOKENS = 8192
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"
PUBLICADO = {"fatos": 64, "hibrido": 69}


def linhas_datadas_uniao(exemplo, k, cli, mod, diretorio, datas):
    """[(unidade, linha)] da uniao v1+v5, ou None se faltar cache.

    E' `varredura_k.linhas_de` com UMA diferenca: preserva de qual unidade cada
    linha veio, porque sem isso nao da' para prefixar a data da sessao. A
    montagem — fatos, aparados de borda que o aterramento rejeitou, celulas de
    tabela convertidas por codigo — e' a mesma, na mesma ordem.
    """
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    pares = []
    for unidade in top:
        if unidade.ts >= len(datas):
            return None
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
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
                relation=str(item.get("relation", "")), object=str(item.get("object", "")),
                quote=janela, start=posicao, end=posicao + len(janela), qualifiers=()))
        linhas = render(fatos).split("\n") if fatos else []
        linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
        pares += [(unidade, linha) for linha in linhas if linha.strip()]
    return pares


def memoria_ku(exemplo, cru_item, cli_extrator, mod, diretorio,
               modo: str = "fatos") -> str | None:
    """A memoria de KU. `fatos` e' a receita RECUPERADA; `hibrido` e' candidata.

    O modo `fatos` — fatos datados da uniao v1+v5 a 2000 palavras, `Today:` no
    topo — foi confirmado por impressao digital: 8 de 8 perguntas de amostra ja'
    estao em cache-leitor com esta memoria exata, 8192 tokens e raciocinio. E' o
    braco de ad120a5, 64/78.

    O modo `hibrido` NAO foi recuperado. A especificacao diz "fatos datados +
    '---' + texto cru do top-k de hoje", e nenhuma das 54 combinacoes de
    (k, separador, ordem) que testei bate no cache. Entao ele roda como
    reconstrucao candidata, com a barra de 69/78 a cumprir, e nao como o braco
    original.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    pares = linhas_datadas_uniao(exemplo, K_FATOS, cli_extrator, mod, diretorio, datas)
    if pares is None:
        return None
    linhas = [linha for _, linha in pares]
    idx = C.selecionar_idx(linhas, str(exemplo.query), ORCAMENTO)
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    datadas = [f"[{datas[pares[i][0].ts].split(' (')[0]}] {linhas[i]}" for i in idx]
    bloco_fatos = "\n".join([f"Today: {hoje}"] + datadas)
    if modo == "fatos":
        return bloco_fatos

    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, min(K_CRU, len(exemplo.units)))]
    return bloco_fatos + "\n---\n" + "\n\n".join(u.text for u in top)


def rodar(modo, exemplos, cru, cli_ex, mod, diretorio, so_verificar):
    memorias, fora = {}, []
    for qid, exemplo in sorted(exemplos.items()):
        m = memoria_ku(exemplo, cru.get(qid, {}), cli_ex, mod, diretorio, modo)
        if m is None:
            fora.append(qid)
        else:
            memorias[qid] = m
    qids = sorted(memorias)
    cli = S.cliente(TOKENS, True)
    hits = sum(1 for q in qids if (L.CACHE_RESPOSTA / f"{request_fingerprint(
        cli, SYSTEM_PROJETO, L.user_leitor(memorias[q], str(exemplos[q].query)))}.json"
    ).exists())
    print(f"\n{modo}: {len(qids)} perguntas, {len(fora)} sem cache/datas, "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f} palavras")
    print(f"  cache hit do leitor: {hits}/{len(qids)} = {hits/max(len(qids),1):.0%}")
    if so_verificar:
        return None

    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_PROJETO) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, "knowledge-update", q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in fora:
        certo[q] = False          # fora da conta conta como erro, nunca some
    acerto = sum(certo.values())
    barra = PUBLICADO[modo]
    print(f"  reconstruido {acerto}/{len(exemplos)}   publicado {barra}"
          f"   delta {acerto - barra:+d}"
          + ("   ABAIXO DA BARRA" if acerto < barra else ""))
    return {"acerto": acerto, "publicado": barra, "cache_hit": hits,
            "sem_cache": fora, "certo": certo, "respostas": respostas}


def main() -> None:
    so_verificar = "--verificar" in sys.argv
    exemplos = {e.id: e for e in datasets.load("lme_ku_s")}
    cru = {i["question_id"]: i for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    print(f"knowledge-update: {len(exemplos)} perguntas")

    saida = {}
    for modo in ("fatos", "hibrido"):
        r = rodar(modo, exemplos, cru, cli_ex, mod, diretorio, so_verificar)
        if r:
            saida[modo] = r
    if saida:
        destino = HERE / "resultados_sistema_ku.json"
        destino.write_text(json.dumps({"n": len(exemplos), **saida}, indent=2,
                                      ensure_ascii=False), encoding="utf-8")
        print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
