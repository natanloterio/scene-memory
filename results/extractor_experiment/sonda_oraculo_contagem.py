#!/usr/bin/env python3
"""O leitor nao sabe contar, ou nao sabe contar no meio de distracao?

Tudo que sabemos ate aqui diz que a subcontagem NAO e' de busca: em 62% delas
todas as sessoes de evidencia ja estavam na memoria, dobrar k nao mexeu, e data
piora. Sobram duas causas e este braco as separa.

O ORACULO: a memoria passa a ter so' os fatos das sessoes que contem a resposta.
Mesma extracao, mesmo render, mesmo seletor, mesmo leitor, mesmo corretor — sai
a distracao e mais nada.

  se o acerto sobe muito  ->  ele SABE contar, e o defeito e' de ESCOPO
  se nao sobe             ->  ele nao conta nem limpo, e o defeito e' o
                              PROCEDIMENTO de contar

CONFUNDIMENTO DECLARADO: junto com a distracao sai o TAMANHO da memoria, e este
braco nao separa os dois. As palavras dos dois lados sao reportadas.

Subconjunto: as 89 perguntas de contagem cujas sessoes de evidencia estao TODAS
no top-10 — e' onde o cache de extracao existe. Controle nelas: 64%.

Previsao e regra de decisao registradas em previsao_oraculo_contagem.json ANTES.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_oraculo_contagem.py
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
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
ORCAMENTO = 2000
CATEGORIA = "multi-session"
NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def _numero(texto):
    m = NUM.search(str(texto).replace("$", ""))
    if not m:
        return None
    try:
        return float(m.group().replace(",", "").rstrip("."))
    except ValueError:
        return None


def linhas_das_unidades(exemplo, unidades, cli, mod, diretorio):
    """As mesmas linhas dos outros bracos, mas so' das unidades pedidas."""
    fatos: list[Extracted] = []
    for unidade in unidades:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM, mod.build_user)
        if not arquivo.exists():
            return None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        fatos.extend(
            Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
            for f in bruto["facts"])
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
    linhas = render(fatos).split("\n") if fatos else []
    for unidade in unidades:
        linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
    return linhas


def main() -> None:
    exemplos, notas, cru = carregar()
    alvos = json.loads((HERE / "subconjunto_contagem.json").read_text(encoding="utf-8"))
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    memorias, fora = {}, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        sids = set(cru[qid].get("answer_session_ids", []))
        unidades = [u for u in exemplo.units if u.session_id in sids]
        linhas = linhas_das_unidades(exemplo, unidades, cli, mod, diretorio)
        if not linhas:
            fora += 1
            continue
        memorias[qid] = C.selecionar(linhas, str(exemplo.query), ORCAMENTO)

    qids = sorted(memorias)
    if fora:
        print(f"  {fora} perguntas sem cache completo, fora da conta")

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
        encoding="utf-8"))[f"{CATEGORIA}|k=10|{ORCAMENTO}"]["por_pergunta"]

    c = sum(controle[q] for q in qids)
    o = sum(certo[q] for q in qids)
    print(f"\n  controle (top-10 inteiro)  {c:>3}/{len(qids)} = {c/len(qids):>4.0%}")
    print(f"  ORACULO (so' a evidencia)  {o:>3}/{len(qids)} = {o/len(qids):>4.0%}"
          f"   {o - c:+d}")
    print(f"\n  palavras: controle 1992 (medido), oraculo "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")

    # a direcao do erro continua sendo o sinal que importa
    abaixo = acima = 0
    for q in qids:
        if certo[q]:
            continue
        a, g = _numero(resp[q]), _numero(str(exemplos[q].gold_answer))
        if a is None or g is None:
            continue
        abaixo += a < g
        acima += a > g
    print(f"\n  nos erros do oraculo: {abaixo} abaixo do gabarito, {acima} acima"
          f"   (no controle era 76% abaixo)")

    ganhou = sorted(q for q in qids if certo[q] and not controle[q])
    perdeu = sorted(q for q in qids if not certo[q] and controle[q])
    print(f"\n  ganhou {len(ganhou)}, perdeu {len(perdeu)}")
    print("\n  amostra dos que ERRAM ATE' COM A EVIDENCIA LIMPA:")
    for q in [x for x in qids if not certo[x]][:8]:
        print(f"    {q}  ouro {str(exemplos[q].gold_answer)[:18]!r:<20} "
              f"resp {resp[q][:40]!r}")

    destino = HERE / "resultados_oraculo_contagem.json"
    destino.write_text(json.dumps(
        {"n": len(qids), "controle": c, "oraculo": o,
         "por_pergunta": certo, "respostas": resp,
         "matcher": sum(match(resp[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
