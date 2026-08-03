#!/usr/bin/env python3
"""Onde o C3 (so' as citacoes, 39 palavras) vai QUEBRAR — classificacao local.

O C3 faz 7 das 17 erradas de temporal-reasoning. Falta o dano nas que hoje
estao CERTAS. Este script nao roda o C3; ele classifica a populacao em risco em
tres baldes, para que a previsao de dano seja por MECANISMO e nao por total.

O balde e' pelo NUMERO DE ANCORAS que a resposta precisa reunir, porque e' isso
que o mecanismo poe em risco: o map devolve UMA citacao por sessao selecionada,
entao cada ancora e' uma chance independente de perder. Medido na tela: o map
escolhe MEDIANA DE 2 sessoes de ~50, e o recall de sessao de ouro e' 32/46 =
70%. Com selecao tao estreita, duas ancoras nao tem folga.

  UMA ANCORA      n_ouro <= 1. Uma citacao datada basta. Deveria sobreviver.
  DUAS ANCORAS    n_ouro == 2. Precisa das duas; perde qualquer uma e erra.
  MUITAS ANCORAS  n_ouro >= 3. Ordem de tres eventos, inventario.

Duas marcas cruzam os baldes:

  contexto     a frase que carrega a resposta traz contraste, negacao ou
               plano-versus-desfecho ("ia fazer X mas acabei fazendo Y"). Uma
               citacao isolada pode INVERTER o sentido — falha que produz
               resposta ERRADA, nao "not mentioned".
  conta itens  a pergunta pede contagem ou ordem. Uma citacao e' um span de
               APOIO, nao um inventario: ela nao consegue dizer "e mais nada
               aconteceu".

Zero chamadas de modelo.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from estado_atual import carregar as carregar_estado  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import AGREGACAO  # noqa: E402

SAIDA = HERE / "resultados_baldes_c3.json"

# ordenacao de N itens: a mesma exigencia de juntar varios fatos, outra forma
ORDEM = re.compile(
    r"\b(what is the order|in order|order of|which .{0,40}\b(first|second|"
    r"third|last|earliest|latest)\b|how many times|how often|list all|"
    r"all the .{0,20}(that|which|I))\b", re.I)

# marcas de contraste / plano-versus-desfecho / negacao na frase da resposta
CONTRASTE = re.compile(
    r"\b(but|however|instead|although|though|actually|originally|initially|"
    r"ended up|was going to|were going to|planned to|had planned|intended|"
    r"changed my mind|switched|cancell?ed|postponed|rescheduled|rather than|"
    r"didn'?t|did not|couldn'?t|could not|wasn'?t|was not|never|no longer|"
    r"turned out|turns out|in the end|finally decided)\b", re.I)

FRASE = re.compile(r"[^.!?\n]+[.!?\n]")
PALAVRA = re.compile(r"[a-z0-9]+")
VAZIAS = {"the", "a", "an", "of", "in", "on", "at", "to", "and", "or", "for",
          "was", "were", "is", "are", "my", "i", "it", "that", "this", "with",
          "you", "did", "do", "have", "has", "had", "about", "from", "by"}


def tokens(texto: str) -> set[str]:
    return {p for p in PALAVRA.findall(str(texto).lower())
            if p not in VAZIAS and len(p) > 2}


def frases_da_resposta(exemplo, ouro_sids: set[str]) -> list[str]:
    """frases das sessoes de ouro que carregam os tokens do gabarito."""
    alvo = tokens(exemplo.gold_answer)
    if not alvo:
        return []
    saida = []
    for u in exemplo.units:
        if ouro_sids and u.session_id not in ouro_sids:
            continue
        for frase in FRASE.findall(u.text):
            se = tokens(frase)
            if len(alvo & se) >= max(1, min(2, len(alvo))):
                saida.append(frase.strip())
    return saida


def classifica(exemplo, cru_item) -> dict:
    query = str(exemplo.query)
    ouro = set(cru_item.get("answer_session_ids", []))
    frases = frases_da_resposta(exemplo, ouro)
    com_contraste = [f for f in frases if CONTRASTE.search(f)]

    # o balde e' pelo NUMERO DE ANCORAS que a resposta precisa reunir, porque
    # e' isso que o mecanismo do C3 poe em risco: o map devolve UMA citacao por
    # sessao selecionada, entao cada ancora e' uma chance independente de perder.
    # Contar itens DENTRO de uma sessao e' risco extra, marcado a parte.
    n = len(ouro)
    balde = ("UMA ANCORA" if n <= 1 else
             "DUAS ANCORAS" if n == 2 else "MUITAS ANCORAS")
    return {"balde": balde, "n_ouro": len(ouro),
            "contexto": bool(com_contraste),
            "conta_itens": bool(AGREGACAO.search(query) or ORDEM.search(query)),
            "forma_agregacao": bool(AGREGACAO.search(query)),
            "forma_ordem": bool(ORDEM.search(query)),
            "frases_da_resposta": len(frases),
            "com_contraste": len(com_contraste),
            "exemplo_contraste": com_contraste[0][:150] if com_contraste else "",
            "palavras_gabarito": len(str(exemplo.gold_answer).split()),
            "pergunta": query}


def main() -> None:
    exemplos, _, cru = carregar()
    estado = carregar_estado()
    tela = json.loads((HERE / "resultados_censo_sessao_tela.json").read_text(
        encoding="utf-8"))

    rota = [q for q, v in estado.items() if v["rota"] == "temporal"]
    certas = [q for q in rota if estado[q]["certo"]]
    erradas = [q for q in rota if not estado[q]["certo"]]
    alvos_tela = set(tela["alvos"])

    print(f"rota temporal: {len(rota)} perguntas, {len(certas)} certas, "
          f"{len(erradas)} erradas")
    print(f"dos {len(alvos_tela)} alvos da tela, {len(alvos_tela & set(rota))} "
          f"estao NESTA rota; {len(alvos_tela - set(rota))} estao em outras\n")

    fichas = {q: classifica(exemplos[q], cru[q]) for q in certas}
    por_balde: dict[str, list[str]] = {}
    for q, f in fichas.items():
        por_balde.setdefault(f["balde"], []).append(q)

    print(f"{'balde':<16}{'n':>5}{'%':>7}   sinais")
    for balde in ("UMA ANCORA", "DUAS ANCORAS", "MUITAS ANCORAS"):
        qs = por_balde.get(balde, [])
        if not qs:
            continue
        ouro = sorted(fichas[q]["n_ouro"] for q in qs)
        gab = sorted(fichas[q]["palavras_gabarito"] for q in qs)
        ctx = sum(fichas[q]["contexto"] for q in qs)
        cnt = sum(fichas[q]["conta_itens"] for q in qs)
        print(f"{balde:<16}{len(qs):>5}{len(qs)/len(certas):>6.0%}   "
              f"ouro mediano {ouro[len(ouro)//2]}, gabarito "
              f"{gab[len(gab)//2]} palavras, contraste {ctx}, conta itens {cnt}")

    SAIDA.write_text(json.dumps({
        "populacao": {"rota_temporal": len(rota), "certas": len(certas),
                      "erradas": len(erradas),
                      "alvos_da_tela_nesta_rota": sorted(alvos_tela & set(rota)),
                      "alvos_da_tela_em_outras_rotas":
                          sorted(alvos_tela - set(rota))},
        "por_balde": {b: sorted(qs) for b, qs in sorted(por_balde.items())},
        "contagem": {b: len(qs) for b, qs in sorted(por_balde.items())},
        "fichas": {q: fichas[q] for q in sorted(fichas)},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n-> {SAIDA.name}")


if __name__ == "__main__":
    main()
