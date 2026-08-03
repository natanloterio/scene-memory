#!/usr/bin/env python3
"""VOTO DE TRES LEITURAS em temporal — o ultimo eixo que nao e' texto de prompt.

Doze bracos de prompt morreram nesta sessao pela mesma lei. Os dois que pagaram
foram MEMORIA (o acervo) e COMPOSICAO (licenca + recencia em KU). Sobra um eixo
que nao acrescenta uma palavra ao pedido: quantas vezes o leitor le.

A auto-consistencia foi medida uma vez — tres sorteios a temperatura 0.7,
sementes 101/202/303 — na rota de CONTAGEM sobre top-20, e rendeu +2. Em
temporal, sobre o acervo, nunca.

TELA BARATA E ASSIMETRICA, declarada antes: os tres sorteios so' nas 11 que o
flash erra. Ruim mata; bom nao e' o braco, e' licenca para rodar as 129.

A temperatura e a semente entram no corpo do pedido, entao cada sorteio tem
chave propria no MESMO cache-leitor — sem diretorio separado, que e' como se le
o cache errado em silencio.

Previsao registrada e commitada ANTES em `previsao_voto_temporal.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_voto_temporal.py
"""
from __future__ import annotations

import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402

from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

TOKENS = 8192
SORTEIOS = ((0.7, 101), (0.7, 202), (0.7, 303))
FIXA_MIN = 4
POOL = 2


def cliente(temp: float, semente: int):
    cli = set_token_budget(make_client("vertex:gemini-3-flash-preview"), TOKENS)
    cli.think = True
    cli.temperature = temp
    cli.seed = semente
    return cli


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    alvos = [q for q, r in pub["rotas"].items() if r == "temporal" and not base.get(q)]
    alvos.sort()
    memorias = {}
    for q in alvos:
        m = memoria_k(exemplos[q], cru[q], 0)
        if m is not None:
            memorias[q] = m[0]
    qids = sorted(memorias)
    print(f"TELA nas {len(qids)} que o flash erra na rota temporal")

    juiz = S.cliente(256, False)
    por_sorteio = {}
    for temp, semente in SORTEIOS:
        cli = cliente(temp, semente)
        with ThreadPoolExecutor(POOL) as pool:
            respostas = dict(zip(qids, pool.map(
                lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                       SYSTEM_PROJETO) or "").strip(), qids)))
        with ThreadPoolExecutor(4) as pool:
            certo = dict(zip(qids, pool.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        por_sorteio[semente] = {"certo": certo, "respostas": respostas}
        print(f"  sorteio semente {semente}: acerta {sum(certo.values())}/{len(qids)}")

    # o VOTO nao e' de nota, e' de RESPOSTA: a resposta mais frequente entre as
    # tres, corrigida uma vez. Votar na nota seria usar o gabarito para escolher.
    voto_certo = {}
    for q in qids:
        contagem = collections.Counter(por_sorteio[s]["respostas"][q]
                                       for _, s in SORTEIOS)
        vencedora = contagem.most_common(1)[0][0]
        voto_certo[q] = S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                           str(exemplos[q].query),
                                           str(exemplos[q].gold_answer), vencedora)
    voto = sum(voto_certo.values())
    uniao = sum(1 for q in qids
                if any(por_sorteio[s]["certo"][q] for _, s in SORTEIOS))
    print(f"\n  VOTO de maioria: {voto}/{len(qids)}   barra >= {FIXA_MIN}")
    print(f"  uniao (ao menos um sorteio acerta): {uniao}/{len(qids)}")
    print(f"  previsao: voto 3 (1-6), uniao 6 (3-9)")
    print("  " + ("LICENCA PARA RODAR AS 129" if voto >= FIXA_MIN else "MORRE AQUI"))

    destino = HERE / "resultados_voto_temporal.json"
    destino.write_text(json.dumps(
        {"n": len(qids), "voto": voto, "uniao": uniao, "barra": FIXA_MIN,
         "por_sorteio": {str(s): sum(v["certo"].values())
                         for s, v in por_sorteio.items()},
         "voto_certo": voto_certo}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
