#!/usr/bin/env python3
"""Um lugar so' decide onde uma extracao mora em disco.

Existe por duas razoes, ambas medidas nesta base:

1. Tres pontos diferentes remontavam o nome do arquivo a mao, e bastava um
   ficar para tras numa mudanca de parametro para a execucao ler o cache errado.

2. Depois que a chave passou a ser a impressao digital do pedido
   (`request_fingerprint`), o NOME deixou de codificar os parametros. Isso e' o
   que torna a chave completa — e quebra qualquer codigo que lia o orcamento ou
   o modo de raciocinio de dentro do nome, como faziam o juiz e a curva de
   orcamento. A saida nao e' voltar a parsear nome: e' o chamador DECLARAR a
   configuracao e perguntar o caminho.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)


def cliente_de(modelo: str, num_predict: int, think: bool = False):
    """O cliente exatamente como a extracao o configurou."""
    if modelo.startswith("vertex:"):
        import scene_memory.reader.vertex  # noqa: F401
    cli = set_token_budget(make_client(modelo), num_predict)
    cli.think = think
    return cli


def caminho(cache_dir: Path, qid: str, unit, cliente, system: str,
            build_user, unit_chars: int = 24000) -> Path:
    fp = request_fingerprint(cliente, system, build_user(unit.text[:unit_chars]))
    return Path(cache_dir) / f"{qid}.{unit.id}.{fp}.json"
