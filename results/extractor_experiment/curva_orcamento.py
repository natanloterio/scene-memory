#!/usr/bin/env python3
"""A pergunta que a arquitetura promete responder, e que ninguem tinha medido:
NUM ORCAMENTO FIXO de tokens, os fatos extraidos preservam mais gold que o
texto bruto?

Ate aqui cada configuracao foi comparada no tamanho que ela por acaso produziu —
v4 com 5953 palavras contra 3-flash com 500 — e isso so' mostrou que quem
preserva mais texto acerta mais. Obvio e inutil: o proposito da extracao e'
caber onde o texto nao cabe.

Aqui todos recebem o MESMO orcamento e cada lado usa a sua melhor selecao:
  - texto bruto: as primeiras B palavras na ordem do retriever (que ja rankeou);
  - cenas extraidas: as linhas mais relevantes a pergunta por BM25, ate B
    palavras — o `recall(query, budget)` que o fact store expoe.

Truncar a cena na ordem de extracao seria uma comparacao injusta: o texto bruto
chega ordenado por relevancia e a cena nao.

Zero chamadas de modelo — tudo sai do cache de extracao.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/curva_orcamento.py
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from extract_qwen import Extracted, render  # noqa: E402
from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import render_scene, wants_assistant_facts  # noqa: E402
from scene_memory.scene.assembly import build_scene  # noqa: E402
from scene_memory.scene.session_facts import extract_session_facts  # noqa: E402

ORCAMENTOS = (150, 300, 600, 1200, 2500, 5000, 10000)
_PALAVRA = re.compile(r"[a-z0-9]+")


def _toks(texto: str) -> list[str]:
    return _PALAVRA.findall(texto.lower())


def selecionar(linhas: list[str], consulta: str, orcamento: int) -> str:
    """As linhas mais relevantes a consulta, ate `orcamento` palavras (BM25).

    BM25 local sobre as linhas da cena — o mesmo criterio do retriever, aplicado
    um nivel abaixo. Sem isto a cena seria truncada na ordem de extracao
    enquanto o texto bruto chega ordenado por relevancia, e a comparacao mediria
    a ordenacao em vez do conteudo.
    """
    if not linhas:
        return ""
    docs = [_toks(linha) for linha in linhas]
    n = len(docs)
    media = sum(len(d) for d in docs) / max(n, 1)
    freq_doc = Counter(termo for d in docs for termo in set(d))
    consulta_toks = _toks(consulta)
    k1, b = 1.5, 0.75

    def pontuar(d: list[str]) -> float:
        tf = Counter(d)
        total = 0.0
        for termo in consulta_toks:
            if termo not in tf:
                continue
            idf = math.log(1 + (n - freq_doc[termo] + 0.5) / (freq_doc[termo] + 0.5))
            norma = k1 * (1 - b + b * len(d) / max(media, 1e-9))
            total += idf * tf[termo] * (k1 + 1) / (tf[termo] + norma)
        return total

    ordem = sorted(range(n), key=lambda i: -pontuar(docs[i]))
    escolhidas, gasto = [], 0
    for i in ordem:
        custo = len(linhas[i].split())
        if gasto + custo > orcamento:
            continue                 # tenta a proxima: cabe linha menor depois
        escolhidas.append(i)
        gasto += custo
        if gasto >= orcamento:
            break
    return "\n".join(linhas[i] for i in sorted(escolhidas))


def cenas_prompt_novo(arm: str, ids: list[str], tops: dict) -> dict[str, list[str]]:
    diretorio = next(HERE.glob(f"cache-*{arm}"), None)
    if diretorio is None:
        return {}
    orcamento = max({p.name.split(".")[2] for p in diretorio.glob("*.json")
                     if len(p.name.split(".")) > 2}, key=lambda s: int(s[2:]))
    saida = {}
    for qid in ids:
        fatos: list[Extracted] = []
        completo = True
        for unidade in tops[qid]:
            caminho = diretorio / f"{qid}.{unidade.id}.{orcamento}.uc24000.json"
            if not caminho.exists():
                completo = False
                break
            fatos.extend(
                Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                for f in json.loads(caminho.read_text(encoding="utf-8"))["facts"])
        if completo:
            saida[qid] = render(fatos).split("\n")
    return saida


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    alvo = set(json.loads((HERE / "prediction.json").read_text(
        encoding="utf-8"))["baseline_12_alvo"]["ids_que_perdem"])
    ids = sorted(i for i, e in exemplos.items()
                 if e.category == "single-session-assistant"
                 and wants_assistant_facts(e.query) and i not in alvo)
    retriever = make_retriever("bm25")
    tops = {}
    for qid in ids:
        e = exemplos[qid]
        por_id = {u.id: u for u in e.units}
        tops[qid] = [por_id[r.unit_id] for r in retriever.retrieve(e.units, e.query, 5)]

    fontes = {qid: [linha for u in tops[qid] for linha in u.text[:24000].split("\n")]
              for qid in ids}

    configs: dict[str, dict[str, list[str]]] = {"texto bruto": fontes}
    for rotulo, arm in [("3-flash", "vertex_gemini-3-flash-preview"),
                        ("2.5-pro", "vertex_gemini-2.5-pro"),
                        ("2.5-flash", "vertex_gemini-2.5-flash")]:
        cenas = cenas_prompt_novo(arm, ids, tops)
        if len(cenas) == len(ids):
            configs[f"prompt novo/{rotulo}"] = cenas
        else:
            print(f"  (pulando {rotulo}: cache incompleto, {len(cenas)}/{len(ids)})")

    v4dir = HERE / "cache-v4frozen-vertex_gemini-3-flash-preview"
    if v4dir.exists():
        from scene_memory.reader.clients import make_client, set_token_budget
        import scene_memory.reader.vertex  # noqa: F401
        cli = set_token_budget(make_client("vertex:gemini-3-flash-preview"), 32768)
        cli.think = False
        v4 = {}
        for qid in ids:                       # cache quente: nao chama a rede
            top = tops[qid]
            f = extract_session_facts(top, cli, cache_key=qid, version="v4",
                                      passes=1, progress=False, cache_dir=v4dir)
            a = extract_session_facts(top, cli, cache_key=qid, version="a1",
                                      passes=1, progress=False, cache_dir=v4dir)
            f = {u.id: list(f.get(u.id, [])) + list(a.get(u.id, [])) for u in top}
            v4[qid] = render_scene(build_scene(top, f)).split("\n")
        configs["v4+a1 congelado"] = v4

    print(f"\ngold sobrevivente em {len(ids)} perguntas nao enviesadas, "
          f"por orcamento de palavras")
    print(f"cada lado usa a sua melhor selecao (BM25 sobre as linhas)\n")
    largura = max(len(n) for n in configs)
    print(f"  {'configuracao':<{largura}}" + "".join(f"{o:>7}" for o in ORCAMENTOS)
          + f"{'    completo':>13}")
    for nome, mapa in configs.items():
        celulas = []
        for orcamento in ORCAMENTOS:
            acertos = sum(match(selecionar(mapa[q], str(exemplos[q].query), orcamento),
                                str(exemplos[q].gold_answer)) for q in ids)
            celulas.append(f"{acertos:>7}")
        inteiro = sum(match("\n".join(mapa[q]), str(exemplos[q].gold_answer)) for q in ids)
        palavras = sum(len(" ".join(mapa[q]).split()) for q in ids) / len(ids)
        print(f"  {nome:<{largura}}" + "".join(celulas)
              + f"{inteiro:>8} ({palavras:.0f}p)")
    print(f"\n  colunas = orcamento em palavras; celula = gold sobrevive /{len(ids)}")


if __name__ == "__main__":
    main()
