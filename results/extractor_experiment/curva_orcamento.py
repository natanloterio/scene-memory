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

from extract_qwen import SYSTEM as _SYSTEM_EXTRATOR  # noqa: E402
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


def selecionar_idx(linhas: list[str], consulta: str, orcamento: int) -> list[int]:
    """As linhas mais relevantes a consulta, ate `orcamento` palavras (BM25).

    BM25 local sobre as linhas da cena — o mesmo criterio do retriever, aplicado
    um nivel abaixo. Sem isto a cena seria truncada na ordem de extracao
    enquanto o texto bruto chega ordenado por relevancia, e a comparacao mediria
    a ordenacao em vez do conteudo.
    """
    if not linhas:
        return []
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
    if not escolhidas:
        # NADA coube inteiro — acontece com unidades de ~1800 palavras num
        # orcamento de 150. Pular tudo devolveria vazio e daria 2/44 ao texto
        # bruto por ARTEFATO da selecao, nao por limitacao dele: um sistema real
        # trunca o melhor item para caber. Sem isto eu estaria inflando a
        # vantagem da extracao no regime exato em que ela e' o argumento.
        return [ordem[0]]          # o melhor item, truncado por quem chamar
    return sorted(escolhidas)


def selecionar(linhas: list[str], consulta: str, orcamento: int) -> str:
    idx = selecionar_idx(linhas, consulta, orcamento)
    if len(idx) == 1 and len(linhas[idx[0]].split()) > orcamento:
        return " ".join(linhas[idx[0]].split()[:orcamento])
    return "\n".join(linhas[i] for i in idx)


# --k=0: usa TODAS as unidades da conversa em vez do top-5 do retriever. E' a
# diferenca entre medir "o retriever ja entregou o contexto certo, extrair
# ajuda?" e medir a arquitetura de verdade — extrair tudo offline e recuperar
# SOBRE os fatos. Com ~51 unidades o bruto tem ~99 mil palavras por pergunta:
# nao comprimir deixa de ser opcao.
K = int(next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--k=")), "5"))


def cenas_prompt_novo(arm: str, ids: list[str], tops: dict,
                      num_predict: int = 32768, think: bool = False
                      ) -> dict[str, list[str]]:
    """A cena por pergunta, montada do cache. Configuracao DECLARADA."""
    from cache_paths import caminho, cliente_de
    from extract_qwen import build_user as _bu

    diretorio = next(HERE.glob(f"cache-*{arm}"), None)
    if diretorio is None:
        return {}
    modelo = ("vertex:" + arm.split("vertex_")[-1] if arm.startswith("vertex_")
              else "ollama:" + arm.split("ollama_")[-1].replace("_", ":", 1))
    cli = cliente_de(modelo, num_predict, think)
    saida = {}
    for qid in ids:
        fatos: list[Extracted] = []
        completo = True
        for unidade in tops[qid]:
            arquivo = caminho(diretorio, qid, unidade, cli, _SYSTEM_EXTRATOR, _bu)
            if not arquivo.exists():
                completo = False
                break
            fatos.extend(
                Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                for f in json.loads(arquivo.read_text(encoding="utf-8"))["facts"])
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
        if K <= 0:
            tops[qid] = list(e.units)
            continue
        por_id = {u.id: u for u in e.units}
        tops[qid] = [por_id[r.unit_id] for r in retriever.retrieve(e.units, e.query, K)]

    fontes = {qid: [linha for u in tops[qid] for linha in u.text[:24000].split("\n")]
              for qid in ids}

    # DUAS linhas de base para o texto bruto, porque uma so' escolheria o
    # resultado que me favorece:
    #  - "bruto (linha)": BM25 sobre CADA LINHA das ~51 unidades. E' mais forte
    #    que qualquer RAG real — ninguem recupera em granularidade de linha —
    #    entao serve de teto pessimista para a extracao.
    #  - "bruto (unidade)": as unidades inteiras na ordem do retriever ate o
    #    orcamento. E' o que um sistema de verdade faz, e o piso.
    # A extracao tem de ser julgada contra as duas.
    unidades = {qid: [u.text[:24000] for u in tops[qid]] for qid in ids}
    if K <= 0:                       # no modo completo o retriever ainda ordena
        unidades = {qid: [por.text[:24000] for por in
                          [ {u.id: u for u in exemplos[qid].units}[r.unit_id]
                            for r in retriever.retrieve(exemplos[qid].units,
                                                        exemplos[qid].query,
                                                        len(exemplos[qid].units))]]
                    for qid in ids}
    configs: dict[str, dict[str, list[str]]] = {
        "bruto (linha)": fontes,
        "bruto (unidade)": unidades,
    }
    for rotulo, arm in [("3-flash", "vertex_gemini-3-flash-preview"),
                        ("2.5-pro", "vertex_gemini-2.5-pro"),
                        ("2.5-flash", "vertex_gemini-2.5-flash")]:
        cenas = cenas_prompt_novo(arm, ids, tops)
        if len(cenas) == len(ids):
            configs[f"prompt novo/{rotulo}"] = cenas
        else:
            print(f"  (pulando {rotulo}: cache incompleto, {len(cenas)}/{len(ids)})")

    v4dir = HERE / "cache-v4frozen-vertex_gemini-3-flash-preview"
    if v4dir.exists() and K > 0:   # v4 so' foi extraido no top-5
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

    base_fatos = configs.get("prompt novo/3-flash")
    if base_fatos is not None:
        # Os dois pools num indice so'. Nao e' mais uma configuracao competindo:
        # e' a PREFERENCIA REVELADA do BM25 quando ele pode escolher entre a
        # linha crua e o fato extraido dela. Se o orcamento apertado for gasto
        # em fatos, eles carregam densidade que a linha nao tem — evidencia que
        # nenhuma comparacao lado a lado consegue dar.
        configs["HIBRIDO pool unico"] = {
            q: list(fontes[q]) + list(base_fatos[q]) for q in ids}

    escopo = "TODAS as unidades" if K <= 0 else f"top-{K} do retriever"
    print(f"\ngold sobrevivente em {len(ids)} perguntas nao enviesadas, "
          f"por orcamento de palavras   [contexto: {escopo}]")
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
    if base_fatos is not None:
        # COTA: metade do orcamento para cada pool, selecionado separadamente.
        # O pool unico deixa o BM25 escolher e ele gasta 4-8% em fatos — linha de
        # conversa e' longa e casa muitos termos, fato e' terso e casa poucos.
        # A cota testa se o problema e' o ranqueador ou o conteudo: se reservar
        # espaco recupera o desempenho dos fatos puros, o gargalo era a regua.
        print(f"\n  === HIBRIDO com COTA (metade do orcamento para cada pool) ===")
        print(f"  {'':<{largura}}" + "".join(f"{o:>7}" for o in ORCAMENTOS))
        celulas = []
        for orcamento in ORCAMENTOS:
            acertos = 0
            for q in ids:
                metade = orcamento // 2
                juntos = (selecionar(fontes[q], str(exemplos[q].query), metade)
                          + "\n"
                          + selecionar(base_fatos[q], str(exemplos[q].query), metade))
                acertos += match(juntos, str(exemplos[q].gold_answer))
            celulas.append(f"{acertos:>7}")
        print(f"  {'cota 50/50':<{largura}}" + "".join(celulas))

        print(f"\n  === o que o POOL UNICO escolheu: fracao do orcamento em FATOS ===")
        print(f"  {'':<{largura}}" + "".join(f"{o:>7}" for o in ORCAMENTOS))
        celulas = []
        for orcamento in ORCAMENTOS:
            palavras_fato = palavras_total = 0
            for q in ids:
                pool = list(fontes[q]) + list(base_fatos[q])
                corte = len(fontes[q])          # indices >= corte sao fatos
                for i in selecionar_idx(pool, str(exemplos[q].query), orcamento):
                    n = len(pool[i].split())
                    palavras_total += n
                    if i >= corte:
                        palavras_fato += n
            celulas.append(f"{palavras_fato/max(palavras_total,1):>6.0%} ")
        print(f"  {'fatos / total':<{largura}}" + "".join(celulas))
        print(f"  (o pool tem os dois; 50% seria indiferenca, >50% e' preferencia)")

    print(f"\n  colunas = orcamento em palavras; celula = gold sobrevive /{len(ids)}")

    if "--juiz" not in sys.argv[1:]:
        print("  (--juiz repete os pontos de cruzamento com o juiz LLM)")
        return
    # O matcher erra 6 de 44 NAS DUAS DIRECOES (VERTEX.md). A ORDENACAO da curva
    # provavelmente aguenta, mas o CRUZAMENTO — onde as linhas se tocam — e'
    # exatamente onde um erro de 6 decide quem ganha. So' os pontos de
    # cruzamento sao rejulgados: julgar a curva inteira seria caro sem responder
    # mais nada.
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from juiz import julgar, _cliente_local
    local = threading.local()
    print(f"\n  === os mesmos pontos, pelo juiz LLM (piso) ===")
    cruzamento = (300, 600, 1200)
    print(f"  {'configuracao':<{largura}}" + "".join(f"{o:>7}" for o in cruzamento))
    for nome, mapa in configs.items():
        celulas = []
        for orcamento in cruzamento:
            recortes = {q: selecionar(mapa[q], str(exemplos[q].query), orcamento)
                        for q in ids}
            with ThreadPoolExecutor(24) as pool:
                vs = list(pool.map(
                    lambda q: julgar(str(exemplos[q].query),
                                     str(exemplos[q].gold_answer),
                                     recortes[q], _cliente_local(local)), ids))
            sim = sum(1 for v in vs if v["suficiente"] is True)
            absteve = sum(1 for v in vs if v["suficiente"] is None)
            # abstencao aparece como "32?1", nunca somada ao lado negativo
            celulas.append(f"{sim}{'?' + str(absteve) if absteve else '':>2}".rjust(7))
        print(f"  {nome:<{largura}}" + "".join(celulas))


if __name__ == "__main__":
    main()
