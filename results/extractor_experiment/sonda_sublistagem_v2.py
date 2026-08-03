#!/usr/bin/env python3
"""SUB-LISTAGEM OU ERRO DE SOMA, v2 — a conta do PROPRIO modelo como instrumento.

O v1 (sonda_sublistagem.py, 066ce46) parou na propria guarda: contar linhas de
item era medir o MEU parser, que discordou de 24 das 40 respostas certas. Este
braco nao tem nocao minha de item: ele avalia por codigo cada expressao
'a op b = c' que o modelo escreveu no rascunho e compara a ULTIMA linha de
agregacao ('Total: 2', '250 - 200 = 50') com a linha ANSWER.

Particao dos erros numericos:
  sem_traco       rascunho sem linha de agregacao — indecomponivel, fora
  conta_falha     a aritmetica escrita reprova por codigo, ou a ANSWER nao
                  copia a agregacao final — reavaliar por codigo mudaria algo
  entrada_errada  o modelo agregou fielmente o proprio rascunho; o erro
                  entrou ANTES da conta (lista curta, duplicata, valor errado)

Guardas (previsao commitada antes em previsao_sublistagem_v2.json, 55175ee):
  instrumento  nos ACERTOS com traco, conta_falha <= 15% — senao mede a si mesmo
  objeto       sem_traco <= 50% dos erros — senao a particao nao alcanca nada
  cache        113 de 113 no cache-leitor, zero chamada nova

DIAGNOSTICO, nao tratamento. Nenhum conserto e' proposto aqui.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_sublistagem_v2.py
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
from sonda_sublistagem import MARCADOR, numero, numero_gabarito  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, TOKENS = 20, 2048
TOL = 0.01

# --- as regras congeladas na previsao ---------------------------------------
NUMU = r"\$?-?\d[\d,]*\.?\d*(?:\s*[a-zA-Z%]+)?"   # numero, $ e unidade opcionais
EXPR = re.compile(rf"(?P<expr>{NUMU}(?:\s*[+\-*/x×]\s*{NUMU})+)\s*=\s*"
                  r"\$?(?P<res>-?\d[\d,]*\.?\d*)")
TOTAL = re.compile(r"^(?:so[,:]? )?(?:the )?(?:grand |in |overall )?"
                   r"(?:total|sum|count|number)\b(?P<resto>.*)$", re.I)
NUM_SOLTO = re.compile(r"-?\d[\d,]*\.?\d*")
OPS = re.compile(r"[+\-*/x×]")


def _f(txt: str) -> float:
    return float(txt.replace(",", "").rstrip("."))


def avaliar_expr(expr: str) -> float | None:
    """Numeros e operadores do trecho casado, na ordem, com precedencia Python."""
    pedacos = []
    resto = expr
    while True:
        m_num = NUM_SOLTO.search(resto)
        if not m_num:
            break
        pedacos.append(m_num.group().replace(",", "").rstrip("."))
        resto = resto[m_num.end():]
        m_op = OPS.search(resto)
        if not m_op:
            break
        pedacos.append(m_op.group().replace("x", "*").replace("×", "*"))
        resto = resto[m_op.end():]
    if len(pedacos) < 3 or len(pedacos) % 2 == 0:
        return None
    try:
        return float(eval("".join(pedacos)))  # noqa: S307 — so' digitos e + - * /
    except (SyntaxError, ZeroDivisionError, ValueError):
        return None


def desmontar(bruto: str) -> dict:
    """O traco de agregacao do rascunho: contas avaliadas + agregacao final."""
    texto = bruto or ""
    corte = texto.upper().rfind("ANSWER:")
    cabeca = texto[:corte] if corte >= 0 else texto
    contas, final = [], None
    for linha in cabeca.splitlines():
        limpa = MARCADOR.sub("", linha).strip()
        if not limpa:
            continue
        m = EXPR.search(limpa)
        if m:
            aval = avaliar_expr(m.group("expr"))
            declarado = _f(m.group("res"))
            contas.append({"linha": limpa, "avaliado": aval, "declarado": declarado,
                           "passa": aval is not None and abs(aval - declarado) <= TOL})
            final = {"tipo": "conta", "linha": limpa, "valor": declarado,
                     "avaliado_por_codigo": aval}
            continue
        t = TOTAL.match(limpa)
        if t:
            n = numero(t.group("resto"))
            if n is not None:
                final = {"tipo": "total", "linha": limpa, "valor": n,
                         "avaliado_por_codigo": None}
    return {"contas": contas, "final": final,
            "conta_interna_ok": all(c["passa"] for c in contas),
            "tem_traco": final is not None}


def main() -> None:
    exemplos, _ = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]

    # ---- as respostas cruas, do cache, zero chamada nova --------------------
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

    pub = json.loads((HERE / "resultados_acerto_seletor.json")
                     .read_text(encoding="utf-8"))["celulas"]["bm25_top20"]

    # ---- desmontagem --------------------------------------------------------
    linhas = {}
    for qid in alvos:
        resposta, tem_linha = extrair_resposta(brutas[qid])
        gold = str(exemplos[qid].gold_answer)
        d = desmontar(brutas[qid])
        nr, ng = numero(resposta), numero_gabarito(gold)
        d.update({
            "pergunta": str(exemplos[qid].query),
            "gold": gold, "resposta": resposta,
            "tem_linha_answer": tem_linha,
            "num_resposta": nr, "num_gold": ng,
            "transcricao_ok": (d["final"] is not None and nr is not None
                               and abs(nr - d["final"]["valor"]) <= TOL),
            "nota_v1": bool(pub["nota_v1"].get(qid)),
            "nota_v2": bool(pub["nota_v2"].get(qid)),
            "matcher": bool(match(resposta, gold)),
        })
        linhas[qid] = d

    sem_answer = [q for q in alvos if not linhas[q]["tem_linha_answer"]]
    sem_traco_113 = [q for q in alvos if not linhas[q]["tem_traco"]]
    print(f"  sem linha ANSWER: {len(sem_answer)}   "
          f"sem traco de agregacao nas 113: {len(sem_traco_113)}")
    n_contas = sum(len(linhas[q]["contas"]) for q in alvos)
    print(f"  linhas de conta explicitas no total: {n_contas} "
          f"(reprovadas por codigo: "
          f"{sum(1 for q in alvos for c in linhas[q]['contas'] if not c['passa'])})")
    print(f"  notas publicadas nesta celula: "
          f"V1 {sum(l['nota_v1'] for l in linhas.values())}  "
          f"V2 {sum(l['nota_v2'] for l in linhas.values())}  "
          f"matcher {sum(l['matcher'] for l in linhas.values())}\n")

    comparaveis = [q for q in alvos
                   if linhas[q]["num_resposta"] is not None
                   and linhas[q]["num_gold"] is not None]
    certos = [q for q in comparaveis
              if abs(linhas[q]["num_resposta"] - linhas[q]["num_gold"]) <= TOL]
    erros = [q for q in comparaveis if q not in set(certos)]

    # ---- GUARDA DO INSTRUMENTO: os acertos tem de fechar --------------------
    acertos_traco = [q for q in certos if linhas[q]["tem_traco"]]
    acertos_falha = [q for q in acertos_traco
                     if not (linhas[q]["conta_interna_ok"]
                             and linhas[q]["transcricao_ok"])]
    fr_inst = len(acertos_falha) / max(len(acertos_traco), 1)
    print(f"  GUARDA DO INSTRUMENTO: acertos com traco {len(acertos_traco)}, "
          f"acusados de conta_falha {len(acertos_falha)} = {fr_inst:.0%} "
          f"(barra: <= 15%) — {'PASSA' if fr_inst <= 0.15 else 'DISPARA, PARA'}")
    for q in acertos_falha:
        print(f"    [{q}] final={linhas[q]['final']} resp={linhas[q]['resposta']!r}")

    # ---- GUARDA DE OBJETO ---------------------------------------------------
    erros_sem_traco = [q for q in erros if not linhas[q]["tem_traco"]]
    fr_obj = len(erros_sem_traco) / max(len(erros), 1)
    print(f"  GUARDA DE OBJETO: {len(erros_sem_traco)} dos {len(erros)} erros "
          f"sem traco = {fr_obj:.0%} (barra: <= 50%) — "
          f"{'PASSA' if fr_obj <= 0.50 else 'DISPARA, PARA'}\n")
    parou = fr_inst > 0.15 or fr_obj > 0.50

    # ---- a particao ---------------------------------------------------------
    baldes = {"conta_falha": [], "entrada_errada": [], "sem_traco": erros_sem_traco}
    for q in erros:
        if not linhas[q]["tem_traco"]:
            linhas[q]["balde"] = "sem_traco"
            continue
        falha = (not linhas[q]["conta_interna_ok"]) or (not linhas[q]["transcricao_ok"])
        balde = "conta_falha" if falha else "entrada_errada"
        baldes[balde].append(q)
        linhas[q]["balde"] = balde
    for q in certos:
        linhas[q]["balde"] = "certo"

    dec = len(baldes["conta_falha"]) + len(baldes["entrada_errada"])
    print(f"  PARTICAO dos {len(erros)} erros numericos "
          f"({len(certos)} certos, {len(comparaveis)} comparaveis de {len(alvos)})")
    print(f"    sem traco (indecomponivel)     {len(erros_sem_traco):>3}")
    for nome, rot in (("conta_falha", "conta do modelo falha"),
                      ("entrada_errada", "conta fiel, entrada errada")):
        n = len(baldes[nome])
        print(f"    {rot:<30} {n:>3}  = {n/max(dec,1):>4.0%} dos decomponiveis")

    daria_gold = [q for q in baldes["conta_falha"]
                  if linhas[q]["final"] and linhas[q]["final"]["tipo"] == "conta"
                  and linhas[q]["final"]["avaliado_por_codigo"] is not None
                  and abs(linhas[q]["final"]["avaliado_por_codigo"]
                          - linhas[q]["num_gold"]) <= TOL]
    print(f"    ... conta reavaliada por codigo daria o gabarito em "
          f"{len(daria_gold)} de {len(baldes['conta_falha'])}")

    for nome in ("entrada_errada", "conta_falha"):
        ids = baldes[nome]
        abaixo = sum(1 for q in ids
                     if linhas[q]["num_resposta"] < linhas[q]["num_gold"])
        print(f"    direcao em {nome}: {abaixo} de {len(ids)} para baixo"
              + (f" = {abaixo/len(ids):.0%}" if ids else ""))

    fr_conta = len(baldes["conta_falha"]) / max(dec, 1)
    print(f"\n  BARRA (previsao_sublistagem_v2.json, 55175ee, commitada antes)")
    print(f"    hipotese morre se conta_falha >= 25% dos decomponiveis: "
          f"{fr_conta:.0%} — {'MORRE' if fr_conta >= 0.25 else 'PASSA'}")

    destino = HERE / "resultados_sublistagem_v2.json"
    destino.write_text(json.dumps({
        "n": len(alvos),
        "celula": "bm25 top-20, texto cru, SYSTEM_ENUMERAR_V2, 2048 tokens, sem truncagem",
        "chamadas_novas": 0,
        "sem_linha_answer": len(sem_answer),
        "sem_traco_nas_113": len(sem_traco_113),
        "linhas_de_conta": {"total": n_contas,
                            "reprovadas": sum(1 for q in alvos
                                              for c in linhas[q]["contas"]
                                              if not c["passa"])},
        "guarda_instrumento": {"acertos_com_traco": len(acertos_traco),
                               "acusados": len(acertos_falha),
                               "fracao": fr_inst, "passa": fr_inst <= 0.15,
                               "ids_acusados": acertos_falha},
        "guarda_objeto": {"erros": len(erros), "sem_traco": len(erros_sem_traco),
                          "fracao": fr_obj, "passa": fr_obj <= 0.50},
        "braco_parou_na_guarda": parou,
        "comparaveis": len(comparaveis), "certos": len(certos),
        "particao": {k: len(v) for k, v in baldes.items()},
        "particao_ids": baldes,
        "conta_corrigida_daria_gold": len(daria_gold),
        "barra": {"conta_falha_fracao": fr_conta,
                  "morre_por_conta": fr_conta >= 0.25},
        "por_pergunta": linhas,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
