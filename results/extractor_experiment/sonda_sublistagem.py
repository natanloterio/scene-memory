#!/usr/bin/env python3
"""SUB-LISTAGEM OU ERRO DE SOMA? O rascunho do enumerar, lido pela primeira vez.

AVISO ESCRITO DEPOIS DE RODAR: A PARTICAO DESTE ARQUIVO E' INVALIDA.
O contador de itens abaixo (`itens_de`) NAO e' a unidade de agregacao do leitor.
Das 40 perguntas do escopo que o leitor ACERTOU, ele bate com a resposta em 16 —
`how many days/hours/pages` pede SOMA ou SUBTRACAO dos numeros dentro das linhas,
e uma linha pode valer dois itens ("Zumba on Tuesdays and Thursdays"). Contar
linhas so' seria valido para item discreto, e nem la' ele fecha (25 de 41).
Nao reutilize `itens_de` como medida de quantos itens o leitor contou.
O que sobreviveu do braco esta em `resultados_sublistagem.md`.

61% dos erros de contagem sao para baixo, e as duas causas possiveis pedem
consertos OPOSTOS: ou o leitor lista certo e soma errado (conserta-se somando por
codigo), ou lista de menos e soma certo (somar por codigo nao muda nada).

O rascunho ja' esta pago. O leitor campeao roda com SYSTEM_ENUMERAR_V2, que manda
escrever uma linha por item ANTES da linha ANSWER, e as 113 respostas CRUAS estao
em cache-leitor. Este braco nao chama o modelo: remonta a memoria (BM25 top-20,
sem truncagem), acha a resposta pela impressao digital do pedido e le' o disco.
Se qualquer uma das 113 faltar, PARA — meio cache nao diagnostica nada.

DIAGNOSTICO, nao tratamento. Nenhum conserto e' proposto aqui.

Previsao registrada e commitada ANTES em `previsao_sublistagem.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_sublistagem.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, TOKENS = 20, 2048          # a celula campea, sem truncagem

# --- as regras de leitura, congeladas na previsao ---------------------------
NUM = re.compile(r"-?\d[\d,]*\.?\d*")
MARCADOR = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s*")
RESUMO = re.compile(
    r"^(total|totals|sum|count|in total|altogether|grand total|number of|so|"
    r"therefore|that is|that's|adding|calculation|summary|count of|number)\b",
    re.I)
ARITMETICA = re.compile(r"^[\d\s$+\-*/=.,x×()]+$")
QUANTOS = re.compile(r"how many", re.I)
PALAVRA_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
               "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
               "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
               "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
               "twenty": 20}


def numero(texto) -> float | None:
    m = NUM.search(str(texto).replace("$", ""))
    if not m:
        return None
    try:
        return float(m.group().replace(",", "").rstrip("."))
    except ValueError:
        return None


def numero_gabarito(gold: str) -> float | None:
    n = numero(gold)
    if n is not None:
        return n
    for palavra in re.findall(r"[a-z]+", str(gold).lower()):
        if palavra in PALAVRA_NUM:
            return float(PALAVRA_NUM[palavra])
    return None


def itens_de(bruto: str) -> list[str]:
    """As linhas de item do rascunho: tudo acima da linha ANSWER que nao e'
    resumo nem aritmetica pura."""
    texto = bruto or ""
    corte = texto.upper().rfind("ANSWER:")
    cabeca = texto[:corte] if corte >= 0 else texto
    itens = []
    for linha in cabeca.splitlines():
        limpa = MARCADOR.sub("", linha).strip()
        if not limpa or RESUMO.match(limpa) or ARITMETICA.match(limpa):
            continue
        itens.append(limpa)
    return itens


def main() -> None:
    exemplos, _ = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    # ---- as respostas cruas, do cache, sem chamada nova ---------------------
    retriever = make_retriever("bm25")
    cli = set_token_budget(make_client(MODELO), TOKENS)
    cli.think = False
    brutas, faltando = {}, []
    for qid in alvos:
        ex = exemplos[qid]
        por_id = {u.id: u for u in ex.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(ex.units, ex.query, min(K, len(ex.units)))]
        memoria = "\n\n".join(u.text for u in top)
        fp = request_fingerprint(cli, SYSTEM_ENUMERAR_V2,
                                 L.user_leitor(memoria, str(ex.query)))
        caminho = L.CACHE_RESPOSTA / f"{fp}.json"
        if not caminho.exists():
            faltando.append(qid)
            continue
        brutas[qid] = json.loads(caminho.read_text(encoding="utf-8"))["texto"]
    if faltando:
        raise SystemExit(f"GUARDA: {len(faltando)} das {len(alvos)} respostas nao "
                         f"estao no cache do leitor. PARA.")
    print(f"{len(alvos)} perguntas de contagem, {len(brutas)} respostas cruas "
          f"lidas do cache — ZERO chamada nova\n")

    # ---- as notas ja' publicadas, para reportar os dois criterios -----------
    pub = json.loads((HERE / "resultados_acerto_seletor.json")
                     .read_text(encoding="utf-8"))["celulas"]["bm25_top20"]

    # ---- desmontagem de cada resposta --------------------------------------
    linhas = {}
    for qid in alvos:
        resposta, tem_linha = extrair_resposta(brutas[qid])
        gold = str(exemplos[qid].gold_answer)
        linhas[qid] = {
            "pergunta": str(exemplos[qid].query),
            "gold": gold,
            "resposta": resposta,
            "tem_linha_answer": tem_linha,
            "n_itens": len(itens_de(brutas[qid])),
            "itens": itens_de(brutas[qid]),
            "num_resposta": numero(resposta),
            "num_gold": numero_gabarito(gold),
            "how_many": bool(QUANTOS.search(str(exemplos[qid].query))),
            "nota_v1": bool(pub["nota_v1"].get(qid)),
            "nota_v2": bool(pub["nota_v2"].get(qid)),
            "matcher": bool(match(resposta, gold)),
            "coberta": bool(pub["coberta"].get(qid)),
        }

    sem_linha = [q for q in alvos if not linhas[q]["tem_linha_answer"]]
    sem_lista = [q for q in alvos if linhas[q]["n_itens"] == 0]
    print(f"  respostas sem a linha ANSWER: {len(sem_linha)}")
    print(f"  respostas sem lista nenhuma:  {len(sem_lista)}")
    print(f"  itens por resposta (mediana): "
          f"{sorted(linhas[q]['n_itens'] for q in alvos)[len(alvos)//2]}")
    print(f"  notas publicadas nesta celula: V1 {sum(l['nota_v1'] for l in linhas.values())}"
          f"  V2 {sum(l['nota_v2'] for l in linhas.values())}"
          f"  matcher {sum(l['matcher'] for l in linhas.values())}\n")

    # ---- guarda de reproducao: a subcontagem de 61% ------------------------
    comparaveis = [q for q in alvos
                   if linhas[q]["num_resposta"] is not None
                   and linhas[q]["num_gold"] is not None]
    errados = [q for q in comparaveis
               if linhas[q]["num_resposta"] != linhas[q]["num_gold"]]
    abaixo = [q for q in errados
              if linhas[q]["num_resposta"] < linhas[q]["num_gold"]]
    frac = len(abaixo) / max(len(errados), 1)
    print(f"  GUARDA: erros numericos {len(errados)} de {len(comparaveis)} "
          f"comparaveis; {len(abaixo)} para baixo = {frac:.0%}")
    reproduz = 0.50 <= frac <= 0.72
    print(f"    a barra pedia [50%, 72%] em torno do 61% dado: "
          f"{'REPRODUZ' if reproduz else 'NAO REPRODUZ'}\n")

    # ---- a particao, no escopo declarado antes -----------------------------
    escopo = [q for q in alvos
              if linhas[q]["how_many"]
              and linhas[q]["num_gold"] is not None
              and linhas[q]["num_resposta"] is not None
              and linhas[q]["tem_linha_answer"]
              and linhas[q]["n_itens"] > 0]
    fora = [q for q in alvos if q not in set(escopo)]
    print(f"  escopo da particao: {len(escopo)} de {len(alvos)} "
          f"('how many' + gabarito com numero + linha ANSWER + lista)")
    print(f"  fora: {len(fora)}  "
          f"(sem 'how many' {sum(1 for q in fora if not linhas[q]['how_many'])}, "
          f"gabarito sem numero {sum(1 for q in fora if linhas[q]['num_gold'] is None)}, "
          f"sem lista {sum(1 for q in fora if linhas[q]['n_itens'] == 0)}, "
          f"sem ANSWER {sum(1 for q in fora if not linhas[q]['tem_linha_answer'])})\n")

    baldes = {"certo": [], "so_lista": [], "so_soma": [], "os_dois": []}
    for q in escopo:
        n, r, g = linhas[q]["n_itens"], linhas[q]["num_resposta"], linhas[q]["num_gold"]
        linhas[q]["lista_bate_gold"] = (n == g)
        linhas[q]["soma_bate_lista"] = (r == n)
        if r == g:
            baldes["certo"].append(q)
        elif n == r:
            baldes["so_lista"].append(q)
        elif n == g:
            baldes["so_soma"].append(q)
        else:
            baldes["os_dois"].append(q)
        linhas[q]["balde"] = next(b for b, v in baldes.items() if q in v)

    err = len(baldes["so_lista"]) + len(baldes["so_soma"]) + len(baldes["os_dois"])
    print(f"  PARTICAO dos {err} erros de contagem no escopo "
          f"({len(baldes['certo'])} certos)")
    for nome, rot in (("so_lista", "lista errada, soma certa"),
                      ("so_soma", "lista certa, soma errada"),
                      ("os_dois", "erra nos dois")):
        n = len(baldes[nome])
        print(f"    {rot:<28} {n:>3}  = {n/max(err,1):>4.0%}")

    abaixo_lista = sum(1 for q in baldes["so_lista"] + baldes["os_dois"]
                       if linhas[q]["n_itens"] < linhas[q]["num_gold"])
    n_lista_errada = len(baldes["so_lista"]) + len(baldes["os_dois"])
    print(f"\n  das {n_lista_errada} listas erradas, {abaixo_lista} sao CURTAS "
          f"= {abaixo_lista/max(n_lista_errada,1):.0%} "
          f"(o resto lista itens DEMAIS)")

    # a soma isolada: em quantas o leitor somou a propria lista corretamente?
    soma_ok = sum(1 for q in escopo if linhas[q]["soma_bate_lista"])
    print(f"  o leitor soma a PROPRIA lista certo em {soma_ok} de {len(escopo)} "
          f"= {soma_ok/max(len(escopo),1):.0%}")

    # cruzamento com cobertura: a lista curta e' busca ou e' leitura?
    for rot, ids in (("com o ouro no top-20", [q for q in escopo if linhas[q]["coberta"]]),
                     ("sem o ouro", [q for q in escopo if not linhas[q]["coberta"]])):
        if not ids:
            continue
        e = [q for q in ids if linhas[q]["balde"] != "certo"]
        sl = sum(1 for q in e if linhas[q]["balde"] == "so_lista")
        ss = sum(1 for q in e if linhas[q]["balde"] == "so_soma")
        print(f"  {rot:<22} {len(ids):>3} perguntas, {len(e)} erros: "
              f"so_lista {sl}, so_soma {ss}, os_dois {len(e)-sl-ss}")

    print(f"\n  BARRA (previsao_sublistagem.json, commitada antes)")
    p_soma = len(baldes["so_soma"]) / max(err, 1)
    print(f"    morre se so_soma >= 25%: {p_soma:.0%} — "
          f"{'MORRE' if p_soma >= 0.25 else 'PASSA'}")
    p_sem = (len(sem_lista) + len(sem_linha)) / len(alvos)
    print(f"    morre se sem_lista+sem_ANSWER > 40% das 113: {p_sem:.0%} — "
          f"{'MORRE' if p_sem > 0.40 else 'PASSA'}")

    destino = HERE / "resultados_sublistagem.json"
    destino.write_text(json.dumps({
        "n": len(alvos),
        "celula": "bm25 top-20, texto cru, SYSTEM_ENUMERAR_V2, 2048 tokens, sem truncagem",
        "chamadas_novas": 0,
        "sem_linha_answer": len(sem_linha),
        "sem_lista": len(sem_lista),
        "guarda_subcontagem": {"erros": len(errados), "abaixo": len(abaixo),
                               "fracao": frac, "reproduz": reproduz},
        "escopo": len(escopo),
        "fora_do_escopo": len(fora),
        "particao": {k: len(v) for k, v in baldes.items()},
        "particao_ids": baldes,
        "listas_curtas": abaixo_lista,
        "listas_erradas": n_lista_errada,
        "soma_da_propria_lista_ok": soma_ok,
        "barras": {"so_soma_fracao": p_soma, "morre_por_soma": p_soma >= 0.25,
                   "sem_rascunho_fracao": p_sem, "morre_por_falta_de_rascunho": p_sem > 0.40},
        "por_pergunta": linhas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
