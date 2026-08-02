#!/usr/bin/env python3
"""O ROTEADOR: forma da pergunta -> (representacao, leitor, orcamento).

Nao existe representacao unica, e isso esta medido nas duas direcoes: datar
ajuda temporal +30 e fere multi-sessao -9; citar ajuda contagem e fere temporal
-6. O que existe e' escolher por pergunta.

O GATILHO E' CODIGO, NAO INSTRUCAO NO PROMPT. Um leitor a quem se pede "decida
voce mesmo como responder" tambem despacha — mas ninguem consegue dizer QUAIS
perguntas ele despachou para onde, e sem isso nao ha' efeito atribuivel. Aqui a
rota de cada pergunta e' um valor de retorno, gravado no resultado.

UMA DEFINICAO SO' PARA CADA COISA. A particao vive em `rota()`, e as tres
memorias em `memoria_*()`. O runner de extracao e a sonda importam daqui —
defini-las duas vezes e' como os dois divergem em silencio.

Previsao registrada e commitada ANTES em `previsao_roteador.json`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from sonda_enumerar import AGREGACAO  # noqa: E402
from sonda_extrator_datado import linhas_datadas  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

# ---------------------------------------------------------------- os gatilhos
#
# TEMPORAL: a pergunta pede onde um evento cai na linha do tempo — o TAMANHO de
# um intervalo ("how many days AGO / PASSED BETWEEN / SINCE"), a ORDEM entre
# eventos ("which happened first", "order of ... earliest to latest"), ou uma
# ancora relativa a hoje ("two weeks ago", "last Thursday").
#
# As clausulas foram escritas LENDO as perguntas e calibradas contra o ROTULO DE
# CATEGORIA — recall 89%, precisao 92% —, nunca contra o acerto por pergunta.
# Isso e' ajuste no dev set e esta declarado como tal na previsao.
TEMPORAL = re.compile("|".join([
    r"how (many|long)\b[^?]*\b(ago|passed|elapsed|since|between|before)\b",
    r"\b(order of|earliest to latest|happened first|most recently)\b",
    r"\b(which|who|what)\b[^?]*\bfirst\b",
    r"\bdid i\b[^?]*\bfirst\b",
    r"\bago\b",
    r"\blast (mon|tues|wednes|thurs|fri|satur|sun)day\b",
    r"how long (had|have|did) i\b",
]), re.I)

# CONTAGEM e' o AGREGACAO que ja' existe em sonda_enumerar.py — o mesmo regex
# que liga o `enumerar`, importado e nao recopiado.
CONTAGEM = AGREGACAO

# PRECEDENCIA, declarada antes de qualquer chamada: TEMPORAL > CONTAGEM.
# Nao e' cosmetica. Nas 33 perguntas de multi-sessao que casam "how many
# days/weeks/months", a rota contagem da' 64% e a temporal 24%; nas 54 temporais
# que casam o mesmo padrao, a rota temporal da' 85% e o tronco 19%. A clausula
# de intervalo exige `ago|passed|since|between|before` justamente para deixar
# "how many days did I spend camping this year" com a contagem.
ROTAS = ("temporal", "contagem", "tronco")


def rota(pergunta: str) -> str:
    """A rota desta pergunta. Funcao SO' do texto — nenhum rotulo do benchmark."""
    texto = str(pergunta)
    if TEMPORAL.search(texto):
        return "temporal"
    if CONTAGEM.search(texto):
        return "contagem"
    return "tronco"


# ------------------------------------------------------- as tres memorias
K_TEMPORAL, ORCAMENTO_TEMPORAL = 10, 2000
K_CONTAGEM = 20
# Nenhum dos 113 textos do top-20 chega perto: o maior tem 293107 chars. O corte
# existe como guarda, e quantas vezes ele morde e' contado e reportado.
CHARS_CONTAGEM = 400000


def memoria_temporal(exemplo, cru_item, cliente_extrator) -> str | None:
    """Fatos do extrator DATADO, cada linha com a data da sessao, `Today:` no topo.

    None quando falta cache de extracao ou as datas nao alinham com as unidades.
    Mesma montagem de `sonda_extrator_datado.py --fonte=datado+sessao`.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    pares = linhas_datadas(exemplo, K_TEMPORAL, cliente_extrator, datas)
    if pares is None:
        return None
    linhas = [linha for _, linha in pares]
    idx = C.selecionar_idx(linhas, str(exemplo.query), ORCAMENTO_TEMPORAL)
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    return "\n".join(
        [f"Today: {hoje}"]
        + [f"[{datas[pares[i][0].ts].split(' (')[0]}] {linhas[i]}" for i in idx])


def memoria_contagem(exemplo) -> tuple[str, bool]:
    """(texto CRU das 20 sessoes do top-20 do BM25, o corte mordeu?)."""
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, min(K_CONTAGEM, len(exemplo.units)))]
    texto = "\n\n".join(u.text for u in top)
    return texto[:CHARS_CONTAGEM], len(texto) > CHARS_CONTAGEM


if __name__ == "__main__":
    import collections

    from scene_memory import datasets

    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    tab = collections.defaultdict(collections.Counter)
    for qid, e in exemplos.items():
        tab[rota(str(e.query))][e.category] += 1
    for r in ROTAS:
        print(f"{r:<10} n={sum(tab[r].values()):>4}  {dict(sorted(tab[r].items()))}")
    print(json.dumps({r: dict(tab[r]) for r in ROTAS}, indent=2))
