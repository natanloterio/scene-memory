#!/usr/bin/env python3
"""Extrator que roda DOIS prompts e junta os fatos.

Existe porque a uniao de v1 e v5 chega a 43/44 — o teto medido — e nenhum dos
dois sozinho passa de 41. Eles tem pontos cegos DIFERENTES:

  - a v5 recupera as perguntas cuja fonte e' item de lista sem verbo
    ("10. Revolution Hall"), que a v1 ignora por nao haver o que extrair no
    formato sujeito-relacao-objeto;
  - a v1 pega uma passagem de prosa que a v5 abandona ao ficar exaustiva com
    listas e tabelas.

E' a mesma forma do outro resultado do dia: representacoes complementares valem
mais que a melhor delas sozinha. Ate aqui isso vivia num script de analise, o
que fazia de 43/44 um numero de relatorio e nao uma capacidade do sistema.

SOBRE A CHAVE DE CACHE. `request_fingerprint` deriva a chave do pedido real, e
aqui ha DOIS pedidos — uma chave so' seria mentira. `SYSTEM` abaixo concatena as
duas instrucoes, entao a impressao digital muda quando QUALQUER uma das duas
muda. Nao e' literalmente "o pedido", e' "todos os pedidos": o invariante que
importa (nada que altere a saida fica de fora da chave) continua valendo.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import extract_qwen as _v1  # noqa: E402
import extract_v5 as _v5  # noqa: E402

Extracted = _v1.Extracted
render = _v1.render
build_user = _v1.build_user

_PARTES = (_v1, _v5)

# Concatenacao das duas instrucoes — ver a nota sobre a chave no docstring.
SYSTEM = "\n\n=== E TAMBEM ===\n\n".join(p.SYSTEM for p in _PARTES)


def _identidade(f: Extracted) -> tuple:
    """Dois extratores enunciam o mesmo fato com palavras quase iguais.

    A deduplicacao e' por (sujeito, relacao, objeto) em caixa baixa. NAO inclui
    a citacao: os dois costumam citar trechos de tamanhos diferentes para o
    mesmo fato, e usar a citacao na identidade deixaria passar duplicata.
    """
    return (f.subject.strip().lower(), f.relation.strip().lower(),
            f.object.strip().lower())


def extract_unit(text: str, client) -> tuple[list[Extracted], list, bool]:
    """Roda cada prompt e junta, preservando a ordem do primeiro.

    O `truncated` devolvido e' OU de qualquer parte: se uma foi cortada, a
    uniao esta incompleta, e esconder isso atras de um "False" da outra e' o
    tipo de silencio que este experimento passou o dia consertando.
    """
    fatos: list[Extracted] = []
    rejeitados: list = []
    cortado = False
    vistos: set[tuple] = set()
    for parte in _PARTES:
        f, r, t = parte.extract_unit(text, client)
        cortado = cortado or t
        rejeitados.extend(r)
        for fato in f:
            chave = _identidade(fato)
            if chave in vistos:
                continue
            vistos.add(chave)
            fatos.append(fato)
    return fatos, rejeitados, cortado
