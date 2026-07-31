#!/usr/bin/env python3
"""Aterra uma citacao APARANDO AS BORDAS — e nunca costurando o meio.

Duas falhas diferentes se escondiam sob o mesmo motivo de rejeicao
("quote not found verbatim in the source"), e elas exigem respostas opostas:

  QUASE-ACERTO (cc539528): o modelo citou
      "learn a back-end programming language, such as Ruby, Python, or PHP."
  e a fonte tem tudo menos a primeira palavra. Um token numa ponta destroi o
  fato inteiro. Isso e' perda gratuita — o conteudo esta la, aterrado.

  COSTURA (6ae235be): o modelo citou
      "Lake Charles Refinery:\\n* Fluid catalytic cracking (FCC)"
  juntando tres pedacos que na fonte estao separados por 90 caracteres de outro
  assunto. Ele fabricou uma passagem contigua a partir de partes distantes. Isso
  NAO e' perda gratuita: aceitar seria deixar o modelo inventar adjacencia, e a
  adjacencia e' o que sustenta a afirmacao "X usa Y".

O criterio que separa os dois: aparar so' as PONTAS. Um quase-acerto sobrevive;
uma costura tem buraco no interior e continua rejeitada.
"""
from __future__ import annotations


def aparar(citacao: str, fonte: str, objeto: str,
           max_tokens_aparados: int = 3) -> tuple[str, int] | None:
    """A maior janela contigua da citacao presente na fonte e contendo o objeto.

    Devolve (citacao_aparada, posicao) ou None. Apara no maximo
    `max_tokens_aparados` palavras de cada ponta: mais que isso deixa de ser
    "o modelo errou a borda" e vira "o modelo citou outra coisa".
    """
    if not citacao or not objeto:
        return None
    tokens = citacao.split()
    alvo = objeto.lower()
    # da janela maior para a menor: preservar o maximo de contexto aterrado
    for cortar in range(max_tokens_aparados * 2 + 1):
        for ini in range(min(cortar, max_tokens_aparados) + 1):
            fim = cortar - ini
            if fim > max_tokens_aparados or ini + fim >= len(tokens):
                continue
            janela = " ".join(tokens[ini:len(tokens) - fim] if fim else tokens[ini:])
            if alvo not in janela.lower():
                continue          # aparou tanto que perdeu o proprio objeto
            posicao = fonte.find(janela)
            if posicao >= 0:
                return janela, posicao
    return None
