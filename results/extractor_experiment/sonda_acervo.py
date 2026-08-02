#!/usr/bin/env python3
"""O ACERVO INTEIRO nas 24 perguntas onde a busca por sessao falha.

A decomposicao por cobertura, medida antes deste braco nas 113 de contagem:

  top-10 CONTEM todo o ouro   89   sistema 71%   teto 87%
  top-10 NAO contem           24   sistema 17%   teto 67%

Doze das 26 perguntas perdidas moram em 21% do conjunto, e nenhuma das nove
intervencoes desta bancada tocou a busca — todas mexeram em extracao,
renderizacao ou leitura.

Aqui nao ha' top-k de sessao: as linhas vem de TODAS as ~49 sessoes, e o
seletor de linha escolhe do acervo. E' a arquitetura que o proprio projeto
declara — extrair offline, recuperar sobre os fatos — e que nunca foi medida
nestas categorias.

RISCO, e' o mesmo regime em que k=20 falhou: ~1400 linhas disputando as mesmas
2000 palavras. Por isso a COBERTURA DA SELECAO e' medida junto — quantas
sessoes de ouro contribuem com pelo menos uma linha escolhida. Ela separa "a
evidencia nao chegou ao leitor" de "chegou e ele errou mesmo assim", e vale
qualquer que seja o total.

Zero chamada de extracao: `extrair_acervo.py` ja encheu o cache.

Previsao registrada e commitada ANTES em `previsao_acervo.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_acervo.py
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
import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo, descobertas  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from sonda_enumerar import (SYSTEM_ENUMERAR_V2, cliente,  # noqa: E402
                            extrair_resposta)
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
ORCAMENTO, TOKENS = 2000, 1024
UNIT_CHARS = 24000
# A unidade de ouro cuja saida o parser marcou como cortada. `finish_reason`
# dizia STOP nas tres que dispararam o guardiao — e o falso positivo ja
# documentado em extract_qwen._parse — mas esta e' de sessao de OURO e veio com
# 16 fatos onde a media e' 27. O resultado e' reportado com e sem ela.
SUSPEITA = "a9f6b44c"


def pares_do_acervo(exemplo, cli, mod, diretorio):
    """[(unidade, linha)] de TODAS as sessoes, ou None se faltar cache."""
    pares = []
    for unidade in exemplo.units:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
        if not arquivo.exists():
            return None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:UNIT_CHARS]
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
    for unidade in exemplo.units:
        pares += [(unidade, f"{s} {r}: {o}")
                  for s, r, o, _ in triplas(unidade.text[:UNIT_CHARS])]
    return pares


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos, _ = descobertas(exemplos, bruto)
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    memorias, fora, candidatas, escolhidas, cobertura = {}, 0, [], [], []
    for qid in alvos:
        pares = pares_do_acervo(exemplos[qid], cli_ex, mod, diretorio)
        if pares is None:
            fora += 1
            continue
        linhas = [linha for _, linha in pares]
        idx = C.selecionar_idx(linhas, str(exemplos[qid].query), ORCAMENTO)
        memorias[qid] = "\n".join(linhas[i] for i in idx)
        candidatas.append(len(linhas))
        escolhidas.append(len(idx))
        ouro = set(bruto[qid].get("answer_session_ids", []))
        vindas = {pares[i][0].session_id for i in idx}
        cobertura.append(len(ouro & vindas) / max(len(ouro), 1))
    qids = sorted(memorias)
    print(f"{len(qids)} perguntas onde o top-10 NAO cobre o ouro"
          + (f", {fora} sem cache FORA DA CONTA" if fora else ""))
    print(f"  linhas candidatas do acervo: {statistics.mean(candidatas):.0f}"
          f"   (no top-10 eram ~285)")
    print(f"  linhas escolhidas: {statistics.mean(escolhidas):.0f}   palavras: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")
    print(f"  COBERTURA DA SELECAO: {statistics.mean(cobertura):.0%} das sessoes "
          f"de ouro contribuem com pelo menos uma linha escolhida")
    plenas = sum(c == 1.0 for c in cobertura)
    print(f"  perguntas com TODAS as sessoes de ouro representadas: "
          f"{plenas}/{len(qids)}")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente(TOKENS)
        return local.c

    with ThreadPoolExecutor(12) as pool:
        brutas = list(pool.map(
            lambda q: L.responder(memorias[q], str(exemplos[q].query),
                                  _cli(), SYSTEM_ENUMERAR_V2), qids))
    pares_r = [extrair_resposta(b) for b in brutas]
    respostas = {q: p[0] for q, p in zip(qids, pares_r)}
    sem_linha = sum(1 for p in pares_r if not p[1])
    if sem_linha:
        print(f"  AVISO: {sem_linha} respostas sem a linha ANSWER")
    with ThreadPoolExecutor(12) as pool:
        avaliadas = list(pool.map(
            lambda q: L.corrigir(str(exemplos[q].query),
                                 str(exemplos[q].gold_answer), respostas[q], _cli()),
            qids))
    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}

    sistema = json.loads((HERE / "resultados_citacao_enumerar.json").read_text(
        encoding="utf-8"))["tripla|enumerar_v2"]["certo"]
    teto = json.loads((HERE / "resultados_teto_contagem.json").read_text(
        encoding="utf-8"))["texto_cru_pensando"]["certo"]

    n = len(qids)
    c = sum(sistema[q] for q in qids if q in sistema)
    a = sum(certo.values())
    t = sum(teto[q] for q in qids if q in teto)
    print(f"\n  {'configuracao':<34}{'acerto':>14}")
    print(f"  {'controle: top-10 + enumerar v2':<34}{c:>4}/{n} = {c/n:>4.0%}")
    print(f"  {'ACERVO INTEIRO + enumerar v2':<34}{a:>4}/{n} = {a/n:>4.0%}"
          f"   {a - c:+d}")
    print(f"  {'teto: texto cru do ouro':<34}{t:>4}/{n} = {t/n:>4.0%}")

    limpos = [q for q in qids if not q.startswith(SUSPEITA)]
    if len(limpos) != n:
        cl = sum(sistema[q] for q in limpos if q in sistema)
        al = sum(certo[q] for q in limpos)
        print(f"\n  sem a pergunta da unidade de ouro suspeita ({n - len(limpos)}): "
              f"controle {cl}/{len(limpos)}, acervo {al}/{len(limpos)}, {al - cl:+d}")

    print(f"\n  BARRA (previsao_acervo.json, commitada antes)")
    print(f"  acervo {a} contra controle {c}: {a - c:+d} — morre com <= 6 "
          f"absolutos: {'PASSA' if a > 6 else 'FALHA'}")

    destino = HERE / "resultados_acervo.json"
    destino.write_text(json.dumps(
        {"n": n, "alvos": qids, "certo": certo, "respostas": respostas,
         "controle": c, "acervo": a, "teto": t,
         "linhas_candidatas": statistics.mean(candidatas),
         "cobertura_selecao": statistics.mean(cobertura),
         "matcher": sum(match(respostas[q], str(exemplos[q].gold_answer))
                        for q in qids) / n},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
