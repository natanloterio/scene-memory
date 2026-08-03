#!/usr/bin/env python3
"""A sonda do CENSO POR SESSAO. O mecanismo esta em `censo_sessao.py`.

Tres modos, e o de vazao vem primeiro de proposito: sem saber quantas
requisicoes por minuto o Vertex aceita com chamadas PEQUENAS, o custo das 129
e' chute. As 12 threads do sistema sao o limite de pedidos de 79 mil palavras,
nao deste braco.

  --vazao   2 perguntas, so' o map, mede requisicoes/min e retentativas
  --tela    as 17 erradas de temporal-reasoning, C1 e C2
  --rota    as 129 da rota temporal, C1 e C2, contra o controle de 118

Previsao em `previsao_censo_sessao.json`, commitada ANTES.
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import censo_sessao as C  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

import scene_memory.reader.vertex as V  # noqa: E402

CONTROLE_129 = 118
BARRA_TELA = 4
BARRA_ABSTENCAO = 3


def alvos_da_tela() -> tuple[list[str], dict, dict]:
    d = json.loads((HERE / "resultados_diagnostico_deficit.json").read_text(
        encoding="utf-8"))["temporal"]["erradas"]
    return ([e["id"] for e in d], {e["id"]: e["rota"] for e in d},
            {e["id"]: e["tipo"] for e in d})


def alvos_da_rota() -> tuple[list[str], dict, dict]:
    pub = json.loads((HERE / "resultados_sistema.json").read_text(
        encoding="utf-8"))
    qids = sorted(q for q, r in pub["rotas"].items() if r == "temporal")
    return qids, {q: "temporal" for q in qids}, {}


def base_de(qids, rotas) -> dict:
    """O acerto de HOJE por pergunta, no arquivo da rota de cada uma."""
    kt = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    ar = json.loads((HERE / "resultados_acervo_rotas.json").read_text(
        encoding="utf-8"))
    fora = {}
    for q in qids:
        r = rotas[q]
        fora[q] = bool(kt.get(q) if r == "temporal" else ar[r]["certo"].get(q))
    return fora


def main() -> None:
    modo = ("vazao" if "--vazao" in sys.argv
            else "rota" if "--rota" in sys.argv else "tela")
    exemplos, notas, cru = carregar()

    if modo == "rota":
        qids, rotas, tipos = alvos_da_rota()
    else:
        qids, rotas, tipos = alvos_da_tela()
        if modo == "vazao":
            qids = qids[:2]

    pool = next((int(a.split("=", 1)[1]) for a in sys.argv[1:]
                 if a.startswith("--pool=")), C.POOL_MAP)
    print(f"modo {modo}: {len(qids)} perguntas, pool={pool}")

    alvos, mapa, contexto, custo = C.rodar_map(exemplos, cru, qids, rotas, pool)

    tent = V.retry_stats()
    print(f"\nMAP  {custo['chamadas_map']} chamadas em {custo['segundos']}s"
          f"   {custo['chamadas_map'] / max(custo['segundos'], 1) * 60:.0f} req/min"
          f"   retentativas {tent}")
    print(f"     entrada {custo['palavras_entrada_map']:,} palavras"
          f"   sem parse {custo['sem_parse']}")
    if modo == "vazao":
        print("\nso' vazao. Nada de acerto medido aqui.")
        return

    # ------------------------------------------------------------- guardas
    pegos = tot = 0
    volumes, censos, selecoes = [], {}, {}
    for q in qids:
        blocos, hoje, alinhadas = contexto[q]
        a, b = C.recall_ouro(mapa[q], blocos, cru[q])
        pegos, tot = pegos + a, tot + b
        idx = C.selecionar(mapa[q], blocos)
        selecoes[q] = idx
        volumes.append(sum(1 for s in mapa[q].values() if s["relevante"]))
        censos[q] = C.censo_de(mapa[q], alvos[q])
    recall = pegos / max(tot, 1)
    med = statistics.median(volumes)
    print(f"\nGUARDAS  recall do ouro {pegos}/{tot} = {recall:.0%}"
          f"   (barra 0.80, previsto 0.91)")
    print(f"         volume mediano {med:.0f} de "
          f"{statistics.median(len(contexto[q][0]) for q in qids):.0f}"
          f"   (barra <=20, previsto 6)")
    print(f"         selecao vazia em {sum(1 for v in volumes if not v)}")

    # ------------------------------------------------------------- reduce
    memorias = {}
    for nome in ("C1", "C2"):
        for q in qids:
            blocos, hoje, alinhadas = contexto[q]
            censo = (C.texto_censo(alvos[q], censos[q], len(blocos))
                     if nome == "C2" else None)
            memorias[(nome, q)] = C.render(rotas[q], blocos, selecoes[q], hoje,
                                           alinhadas, censo or None)

    juiz = S.cliente(256, False)
    saida = {}
    for nome in ("C1", "C2"):
        with ThreadPoolExecutor(C.POOL_REDUCE) as p:
            respostas = dict(zip(qids, p.map(
                lambda q: C.responder_reduce(rotas[q], memorias[(nome, q)],
                                             str(exemplos[q].query)), qids)))
        with ThreadPoolExecutor(C.POOL_REDUCE) as p:
            certo = dict(zip(qids, p.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        pal = statistics.mean(len(memorias[(nome, q)].split()) for q in qids)
        saida[nome] = {"certo": certo, "respostas": respostas,
                       "palavras_memoria": round(pal),
                       "acerto": sum(certo.values())}

    # ------------------------------------------------------------- veredito
    if modo == "tela":
        print(f"\n{'celula':<6}{'acerto':>10}{'abstencao':>12}{'outras':>9}"
              f"{'palavras':>10}")
        abs_ids = [q for q in qids if tipos.get(q) == "abstencao"]
        out_ids = [q for q in qids if tipos.get(q) != "abstencao"]
        for nome in ("C1", "C2"):
            c = saida[nome]["certo"]
            print(f"{nome:<6}{sum(c.values()):>6}/{len(qids):<3}"
                  f"{sum(c[q] for q in abs_ids):>8}/{len(abs_ids):<3}"
                  f"{sum(c[q] for q in out_ids):>6}/{len(out_ids):<3}"
                  f"{saida[nome]['palavras_memoria']:>10}")
        print("       teto do oraculo 9/17, sendo 1/6 em abstencao")
        melhor = max(saida, key=lambda k: saida[k]["acerto"])
        ok = saida[melhor]["acerto"] >= BARRA_TELA
        okb = sum(saida["C2"]["certo"][q] for q in abs_ids) >= BARRA_ABSTENCAO
        print(f"\n  barra C1/C2 >= {BARRA_TELA} das 17: "
              f"{'PASSA' if ok else 'MORRE'} ({melhor} com {saida[melhor]['acerto']})")
        print(f"  barra C2 >= {BARRA_ABSTENCAO} das 6 de abstencao: "
              f"{'PASSA' if okb else 'MORRE'}")
        for nome in ("C1", "C2"):
            for q in qids:
                if saida[nome]["certo"][q]:
                    print(f"    {nome} consertou [{tipos.get(q,'')}] {q}: "
                          f"{str(exemplos[q].query)[:70]}")
    else:
        base = base_de(qids, rotas)
        print(f"\n{'celula':<6}{'acerto':>10}{'delta':>8}{'virou':>8}"
              f"{'quebrou':>9}{'palavras':>10}")
        print(f"{'hoje':<6}{sum(base.values()):>6}/{len(qids):<3}")
        for nome in ("C1", "C2"):
            c = saida[nome]["certo"]
            virou = sum(1 for q in qids if c[q] and not base[q])
            quebrou = sum(1 for q in qids if base[q] and not c[q])
            print(f"{nome:<6}{sum(c.values()):>6}/{len(qids):<3}"
                  f"{sum(c.values()) - CONTROLE_129:>+8}{virou:>8}{quebrou:>9}"
                  f"{saida[nome]['palavras_memoria']:>10}")
        print(f"  controle {CONTROLE_129}; barra PAGA >= {CONTROLE_129 + 3}")
        cat = collections.Counter()
        n = collections.Counter()
        for q in qids:
            n[notas[q]["categoria"]] += 1
        for nome in ("C1", "C2"):
            for q in qids:
                cat[(nome, notas[q]["categoria"])] += saida[nome]["certo"][q]
        print(f"\n{'categoria (dentro da rota)':<30}{'hoje':>7}{'C1':>7}{'C2':>7}")
        for k in sorted(n):
            h = sum(base[q] for q in qids if notas[q]["categoria"] == k)
            print(f"{k:<30}{h:>7}{cat[('C1', k)]:>7}{cat[('C2', k)]:>7}"
                  f"   de {n[k]}")

    destino = HERE / f"resultados_censo_sessao_{modo}.json"
    destino.write_text(json.dumps(
        {"modo": modo, "n": len(qids), "custo": custo,
         "recall_ouro": [pegos, tot], "volume_mediano": med,
         "alvos": alvos, "selecoes": selecoes, "censos": censos,
         "tipos": tipos,
         **{k: {kk: vv for kk, vv in v.items()} for k, v in saida.items()}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
