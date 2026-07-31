#!/usr/bin/env python3
"""Converte tabela markdown em triplas, por CODIGO — nao por modelo.

A ideia e' do usuario: um conjunto de triplas que compartilha esquema JA E' uma
tabela. Sujeitos viram linhas, relacoes viram colunas, objetos viram celulas.
Nao falta estrutura nova; falta alguem produzir essas triplas.

E o extrator nao produz. Medido em 7161e7e2: a tabela tem 34 linhas de dado e o
prompt v5 diz, com todas as letras, que "EVERY CELL OF A TABLE IS A FACT" —
saíram ZERO celulas. O modelo resumiu a tabela em prosa.

Por que codigo e nao um prompt melhor: uma tabela markdown e' estrutura
EXPLICITA. `| Week 1 | Agent 1 | ... |` tem separador, cabecalho e alinhamento
escritos no texto. Converter isso e' analise sintatica, nao interpretacao — e'
exato, e nao ha alucinacao possivel. E' o caso invertido da licao do dia:
modelo para prosa, onde a estrutura e' implicita; codigo para tabela, onde ela
esta escrita.

O aterramento sai de graca: a citacao de cada celula e' A LINHA INTEIRA da
tabela, que a contem literalmente. Passa na mesma regra que rejeitou as
junçoes que o modelo tentou inventar.
"""
from __future__ import annotations

import re

_LINHA = re.compile(r"^\s*\|(.+)\|\s*$")
_SEPARADOR = re.compile(r"^[\s\|:\-]+$")


def _celulas(linha: str) -> list[str]:
    m = _LINHA.match(linha)
    return [c.strip() for c in m.group(1).split("|")] if m else []


def tabelas(texto: str) -> list[tuple[list[str], list[list[str]]]]:
    """(cabecalho, linhas) de cada tabela markdown do texto."""
    achadas = []
    bloco: list[str] = []
    for linha in texto.split("\n") + [""]:
        if _LINHA.match(linha):
            bloco.append(linha)
            continue
        if len(bloco) >= 3 and _SEPARADOR.match(bloco[1]):
            cab = _celulas(bloco[0])
            corpo = [_celulas(x) for x in bloco[2:]]
            achadas.append((cab, [c for c in corpo if len(c) == len(cab)]))
        bloco = []
    return achadas


def triplas(texto: str) -> list[tuple[str, str, str, str]]:
    """(sujeito, relacao, objeto, citacao) — uma por celula com conteudo.

    Sujeito e' o rotulo da linha (primeira coluna), relacao e' o cabecalho da
    coluna, objeto e' a celula. A citacao e' a linha inteira: contem a celula
    literalmente, entao o aterramento por trecho verbatim vale sem excecao.

    Celula vazia nao vira fato — "nao ha valor aqui" e' diferente de "o valor e'
    vazio", e afirmar a segunda coisa seria inventar.
    """
    saida = []
    for cab, corpo in tabelas(texto):
        for celulas in corpo:
            rotulo = celulas[0]
            if not rotulo:
                continue
            linha_texto = "| " + " | ".join(celulas) + " |"
            for coluna, valor in zip(cab[1:], celulas[1:]):
                if not valor or not coluna:
                    continue
                saida.append((rotulo, coluna, valor, linha_texto))
    return saida
