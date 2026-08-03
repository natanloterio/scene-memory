#!/usr/bin/env python3
"""A sonda do CENSO POR SESSAO. O mecanismo esta em `censo_sessao.py`.

Quatro modos, e os dois primeiros vem antes de proposito.

  --vazao    2 perguntas, so' o map, mede requisicoes/min e retentativas
  --barato   B2/B3/B5: pureza SEM modelo de selecao — o controle do canal A
  --tela     as 17 erradas de temporal-reasoning: C1 (foco) e C2 (foco+censo)
  --rota     as 129 da rota temporal, contra o controle de 118

POR QUE O `--barato` VEM ANTES DO MAP. O BM25 poe uma sessao de ouro na posicao
1 (mediana) e o ouro inteiro dentro do top-20 em 15 das 17. Achar nunca foi o
gargalo; o que falta e' PARAR. Cortar em k=2 tambem para, e custa 17 chamadas
em vez de 875. Se o corte burro ja' paga, o map por modelo tem de bater ELE.

Acrescente `--129` a `--barato` para rodar as celulas baratas na rota inteira.

Previsoes em `previsao_censo_sessao.json` e nas duas emendas, commitadas ANTES.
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
KS_BARATO = (2, 3, 5)


def alvos_da_tela():
    d = json.loads((HERE / "resultados_diagnostico_deficit.json").read_text(
        encoding="utf-8"))["temporal"]["erradas"]
    return ([e["id"] for e in d], {e["id"]: e["rota"] for e in d},
            {e["id"]: e["tipo"] for e in d})


def alvos_da_rota():
    pub = json.loads((HERE / "resultados_sistema.json").read_text(
        encoding="utf-8"))
    qids = sorted(q for q, r in pub["rotas"].items() if r == "temporal")
    return qids, {q: "temporal" for q in qids}, {}


def alvos_das_outras_rotas(n_amostra: int = 60):
    """Os 5 alvos do C3 que estao FORA da rota temporal, mais uma amostra das
    CERTAS de tronco e contagem.

    POR QUE ESTE RECORTE. Dos 7 que o C3 conserta na tela, so' 2 estao na rota
    temporal — os outros 5 estao em contagem e tronco, e la' o ganho ainda nao
    foi medido contra o dano. A hipotese e' que o dano do C3 e' ESPECIFICO de
    temporal, onde a resposta e' calculada a partir de duas ancoras de data e
    uma citacao de 30 palavras corta uma delas; onde a resposta e' um valor
    ESCRITO, a citacao deveria bastar.

    A ARITMETICA JA' QUASE DECIDE, e por isso a barra e' dura: o ganho
    disponivel fora da rota temporal e' 5 perguntas, contra ~250 certas nas duas
    rotas. Para o C3 pagar, a taxa de quebra tem de ficar abaixo de 2% — o que
    na amostra de 60 significa NO MAXIMO UMA quebra.
    """
    import random  # noqa: PLC0415
    pub = json.loads((HERE / "resultados_sistema.json").read_text(
        encoding="utf-8"))
    ar = json.loads((HERE / "resultados_acervo_rotas.json").read_text(
        encoding="utf-8"))
    tela = json.loads((HERE / "resultados_censo_sessao_tela.json").read_text(
        encoding="utf-8"))
    ganho = [q for q, v in tela["C3"]["certo"].items()
             if v and pub["rotas"][q] != "temporal"]
    certas = sorted(q for r in ("tronco", "contagem")
                    for q, v in ar[r]["certo"].items()
                    if v and q not in ganho)
    amostra = random.Random(42).sample(certas, min(n_amostra, len(certas)))
    qids = sorted(set(ganho) | set(amostra))
    return (qids, {q: pub["rotas"][q] for q in qids},
            {q: ("ganho" if q in ganho else "dano") for q in qids})


def base_de(qids, rotas) -> dict:
    """O acerto de HOJE por pergunta, no arquivo da rota de cada uma."""
    kt = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    ar = json.loads((HERE / "resultados_acervo_rotas.json").read_text(
        encoding="utf-8"))
    return {q: bool(kt.get(q) if rotas[q] == "temporal"
                    else ar[rotas[q]]["certo"].get(q)) for q in qids}


def avaliar(qids, rotas, exemplos, notas, memorias, juiz) -> dict:
    with ThreadPoolExecutor(C.POOL_REDUCE) as p:
        respostas = dict(zip(qids, p.map(
            lambda q: C.responder_reduce(rotas[q], memorias[q],
                                         str(exemplos[q].query)), qids)))
    with ThreadPoolExecutor(C.POOL_REDUCE) as p:
        certo = dict(zip(qids, p.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    return {"certo": certo, "respostas": respostas,
            "acerto": sum(certo.values()),
            "palavras_memoria": round(statistics.mean(
                len(memorias[q].split()) for q in qids))}


def tabela_tela(saida, qids, tipos, exemplos) -> None:
    abs_ids = [q for q in qids if tipos.get(q) == "abstencao"]
    out_ids = [q for q in qids if tipos.get(q) != "abstencao"]
    print(f"\n{'celula':<8}{'acerto':>10}{'abstencao':>12}{'outras':>10}"
          f"{'palavras':>10}")
    for nome, v in saida.items():
        c = v["certo"]
        print(f"{nome:<8}{v['acerto']:>6}/{len(qids):<3}"
              f"{sum(c[q] for q in abs_ids):>8}/{len(abs_ids):<3}"
              f"{sum(c[q] for q in out_ids):>7}/{len(out_ids):<3}"
              f"{v['palavras_memoria']:>10}")
    print(f"{'hoje':<8}{0:>6}/{len(qids):<3}{0:>8}/{len(abs_ids):<3}"
          f"{0:>7}/{len(out_ids):<3}{'~79 mil':>10}")
    print(f"{'oraculo':<8}{9:>6}/{len(qids):<3}{1:>8}/{len(abs_ids):<3}"
          f"{8:>7}/{len(out_ids):<3}{5207:>10}")
    melhor = max(saida, key=lambda k: saida[k]["acerto"])
    print(f"\n  barra >= {BARRA_TELA} das 17: "
          f"{'PASSA' if saida[melhor]['acerto'] >= BARRA_TELA else 'MORRE'}"
          f"  ({melhor} com {saida[melhor]['acerto']})")
    if "C2" in saida:
        n = sum(saida["C2"]["certo"][q] for q in abs_ids)
        print(f"  barra C2 >= {BARRA_ABSTENCAO} das 6 de abstencao: "
              f"{'PASSA' if n >= BARRA_ABSTENCAO else 'MORRE'}  ({n})")
    for nome, v in saida.items():
        for q in qids:
            if v["certo"][q]:
                print(f"    {nome} consertou [{tipos.get(q, '')}] {q}: "
                      f"{str(exemplos[q].query)[:66]}")


def tabela_rota(saida, qids, rotas, notas) -> None:
    base = base_de(qids, rotas)
    print(f"\n{'celula':<8}{'acerto':>10}{'delta':>8}{'virou':>8}{'quebrou':>9}"
          f"{'palavras':>10}")
    print(f"{'hoje':<8}{sum(base.values()):>6}/{len(qids):<3}")
    for nome, v in saida.items():
        c = v["certo"]
        print(f"{nome:<8}{v['acerto']:>6}/{len(qids):<3}"
              f"{v['acerto'] - CONTROLE_129:>+8}"
              f"{sum(1 for q in qids if c[q] and not base[q]):>8}"
              f"{sum(1 for q in qids if base[q] and not c[q]):>9}"
              f"{v['palavras_memoria']:>10}")
    print(f"  controle {CONTROLE_129}; barra PAGA >= {CONTROLE_129 + 3}")
    n = collections.Counter(notas[q]["categoria"] for q in qids)
    print(f"\n{'categoria (dentro da rota)':<30}{'hoje':>6}"
          + "".join(f"{k:>7}" for k in saida) + "     de")
    for cat in sorted(n):
        alvo = [q for q in qids if notas[q]["categoria"] == cat]
        print(f"{cat:<30}{sum(base[q] for q in alvo):>6}"
              + "".join(f"{sum(v['certo'][q] for q in alvo):>7}"
                        for v in saida.values())
              + f"     {n[cat]}")


def tabela_outras(saida, qids, tipos, exemplos) -> None:
    """Ganho e dano SEPARADOS. Somar os dois esconderia exatamente o efeito."""
    ganho = [q for q in qids if tipos[q] == "ganho"]
    dano = [q for q in qids if tipos[q] == "dano"]
    print(f"\n{'celula':<8}{'ganho (hoje 0)':>18}{'dano (hoje ' + str(len(dano)) + ')':>20}"
          f"{'quebras':>10}{'taxa':>8}{'palavras':>10}")
    for nome, v in saida.items():
        c = v["certo"]
        g = sum(c[q] for q in ganho)
        d = sum(c[q] for q in dano)
        quebras = len(dano) - d
        print(f"{nome:<8}{g:>13}/{len(ganho):<4}{d:>15}/{len(dano):<4}"
              f"{quebras:>10}{quebras/max(len(dano),1):>8.0%}"
              f"{v['palavras_memoria']:>10}")
    print(f"\n  barra declarada ANTES: para o C3 pagar fora da rota temporal a"
          f" quebra tem de ficar abaixo de 2% — no maximo UMA em {len(dano)}.")
    print(f"  o ganho disponivel fora da rota e' {len(ganho)} perguntas contra"
          f" ~250 certas nas duas rotas.")
    for nome, v in saida.items():
        for q in dano:
            if not v["certo"][q]:
                print(f"    {nome} QUEBROU {q}: {str(exemplos[q].query)[:62]}")


def tabela_procedencia(saida, qids, proced) -> None:
    """O corte que decide: o ganho existe SO' onde a citacao esta certa?"""
    base = base_de(qids, {q: "temporal" for q in qids})
    print(f"\n{'de onde veio a citacao':<26}{'n':>5}{'hoje':>7}"
          + "".join(f"{k:>7}" for k in saida) + f"{'  delta':>8}")
    for grupo in ("ouro_completo", "ouro_parcial", "errada", "zero"):
        alvo = [q for q in qids if proced.get(q) == grupo]
        if not alvo:
            continue
        h = sum(base[q] for q in alvo)
        linha = "".join(f"{sum(v['certo'][q] for q in alvo):>7}"
                        for v in saida.values())
        ultimo = sum(list(saida.values())[-1]["certo"][q] for q in alvo)
        print(f"{grupo:<26}{len(alvo):>5}{h:>7}{linha}{ultimo - h:>+8}")
    print("  'zero' e' o CONTROLE INTERNO: sem citacao o pedido e' identico ao"
          " de hoje, entao qualquer diferenca ali e' ruido do corretor.")


def main() -> None:
    modo = ("vazao" if "--vazao" in sys.argv
            else "barato" if "--barato" in sys.argv
            else "outras" if "--outras" in sys.argv
            else "rota" if "--rota" in sys.argv else "tela")
    exemplos, notas, cru = carregar()
    grande = modo == "rota" or (modo == "barato" and "--129" in sys.argv)
    if modo == "outras":
        qids, rotas, tipos = alvos_das_outras_rotas()
    else:
        qids, rotas, tipos = alvos_da_rota() if grande else alvos_da_tela()
    if modo == "vazao":
        qids = qids[:2]
    pool = next((int(a.split("=", 1)[1]) for a in sys.argv[1:]
                 if a.startswith("--pool=")), C.POOL_MAP)
    print(f"modo {modo}: {len(qids)} perguntas, pool={pool}")

    juiz = S.cliente(256, False)
    saida, extra = {}, {}

    # ------------------------------------------------- celulas SEM modelo de selecao
    if modo == "barato":
        for k in KS_BARATO:
            memorias = {}
            for q in qids:
                blocos, hoje, alin = C.blocos_de(exemplos[q], cru[q])
                memorias[q] = C.render(rotas[q], blocos,
                                       C.selecao_bm25(exemplos[q], k), hoje,
                                       alin, None)
            saida[f"B{k}"] = avaliar(qids, rotas, exemplos, notas, memorias,
                                     juiz)
    else:
        # ------------------------------------------------------------- map
        alvos, mapa, contexto, custo = C.rodar_map(exemplos, cru, qids, rotas,
                                                   pool)
        print(f"\nMAP  {custo['chamadas_map']} chamadas em {custo['segundos']}s"
              f"   {custo['chamadas_map'] / max(custo['segundos'], 1) * 60:.0f}"
              f" req/min   retentativas {V.retry_stats()}")
        print(f"     entrada {custo['palavras_entrada_map']:,} palavras"
              f"   sem parse {custo['sem_parse']}"
              f"   sessoes bloqueadas pelo filtro {custo.get('bloqueadas', 0)}")
        if modo == "vazao":
            print("\nso' vazao. Nada de acerto medido aqui.")
            return

        pegos = tot = 0
        volumes, censos, selecoes = [], {}, {}
        for q in qids:
            blocos = contexto[q][0]
            a, b = C.recall_ouro(mapa[q], blocos, cru[q])
            pegos, tot = pegos + a, tot + b
            selecoes[q] = C.selecionar(mapa[q], blocos)
            volumes.append(sum(1 for s in mapa[q].values() if s["relevante"]))
            censos[q] = C.censo_de(mapa[q], alvos[q])
        med = statistics.median(volumes)
        print(f"\nGUARDAS  recall do ouro {pegos}/{tot} = {pegos/max(tot,1):.0%}"
              f"   (barra 0.80)")
        print(f"         volume mediano {med:.0f} de "
              f"{statistics.median(len(contexto[q][0]) for q in qids):.0f}"
              f"   (barra dura <=10; o oraculo tem 2)")
        print(f"         selecao vazia em {sum(1 for v in volumes if not v)}"
              f"   claims medianas {statistics.median(len(alvos[q]) for q in qids):.0f}")
        zero = sum(1 for q in qids if censos[q] and min(censos[q]) == 0)
        print(f"         censo com alguma claim ZERO em {zero} de {len(qids)}")
        extra = {"recall_ouro": [pegos, tot], "volume_mediano": med,
                 "custo": custo, "alvos": alvos, "selecoes": selecoes,
                 "censos": censos, "censo_zero": zero}

        celulas = [a.split("=", 1)[1].split(",") for a in sys.argv[1:]
                   if a.startswith("--celulas=")]
        proced = {}
        for nome in (celulas[0] if celulas else ["C1", "C2", "C3"]):
            memorias = {}
            for q in qids:
                blocos, hoje, alin = contexto[q]
                if nome in ("C4", "C5"):
                    al, ct = C.filtrar_meta(alvos[q], censos[q])
                elif nome == "C2":
                    al, ct = alvos[q], censos[q]
                else:
                    al, ct = [], []
                censo = C.texto_censo(al, ct, len(blocos)) if al else None
                if nome == "C6":
                    memorias[q], tem = C.render_acervo_com_citacoes(
                        exemplos[q], cru[q], blocos, mapa[q], selecoes[q], alin)
                    proced[q] = C.procedencia(mapa[q], blocos, cru[q],
                                              selecoes[q])
                elif nome in ("C3", "C5"):
                    memorias[q] = C.render_trechos(
                        rotas[q], blocos, mapa[q], selecoes[q], hoje, alin, censo)
                else:
                    memorias[q] = C.render(rotas[q], blocos, selecoes[q], hoje,
                                           alin, censo)
            saida[nome] = avaliar(qids, rotas, exemplos, notas, memorias, juiz)
        if proced:
            extra["procedencia"] = proced
            tabela_procedencia(saida, qids, proced)

    if modo == "outras":
        tabela_outras(saida, qids, tipos, exemplos)
    elif grande:
        tabela_rota(saida, qids, rotas, notas)
    else:
        tabela_tela(saida, qids, tipos, exemplos)

    destino = HERE / f"resultados_censo_sessao_{modo}{'_129' if grande else ''}.json"
    # FUNDE em vez de sobrescrever, e a licao ja' esta paga neste repositorio:
    # `sonda_acervo_rotas.py` perdeu duas celulas porque a rodada seguinte foi
    # menor. Rodar --celulas=C6 aqui apagaria C1..C5 da mesma forma.
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps(
        {**anterior, "modo": modo, "n": len(qids), "tipos": tipos,
         **extra, **saida},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
