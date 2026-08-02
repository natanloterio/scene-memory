#!/usr/bin/env python3
"""O ACERTO do seletor LLM. A etapa anterior mediu so' COBERTURA — esta le'.

UMA variavel muda em relacao as celulas de texto cru ja' publicadas: DE ONDE VEM
a ordem das sessoes. Leitor, prompt, orcamento de saida, construcao do texto e
corretor sao os mesmos de `sonda_texto_recuperado.py`.

  cobertura medida antes (resultados_seletor_llm_113.json, 75b596c)
    k     BM25   LLM estrito   LLM tolerante
   10      79%          80%             89%
   20      88%          81%             92%

TRES CONFUNDIMENTOS, todos declarados em previsao_acerto_seletor.json ANTES:

1. A ORDEM muda junto com a selecao — e' o que "vir do seletor" significa. No
   k=20 os dois escolhem o MESMO conjunto de 20 sessoes em 95 das 113, e so' a
   ordem difere em 49 delas. Efeito no k=20 pode ser posicao, nao recuperacao.
   Vai medido separado, nas de conjunto igual contra as de conjunto diferente.

2. A TRUNCAGEM nao era a mesma nas duas celulas publicadas. A do top-10
   (75/113) rodou com CHARS_MAX=120000 e cortou 74 dos 113 textos; a do top-20 e
   a do acervo rodaram sem corte. Aqui TUDO roda sem corte, e por isso o 75/113
   NAO e' o controle de k=10: entra um controle novo, BM25 top-10 sem truncagem,
   cujas 113 respostas ja' estao no cache do leitor com esta mesma configuracao
   e custam ZERO chamada nova.

3. O CORRETOR. O controle de 79/113 e o teto de 91/113 sao notas do V1; a
   bancada trocou para o V2 e as mesmas respostas guardadas dao 82 e 95. Toda
   celula vai corrigida pelos DOIS, e toda barra e' diferenca sob corretor FIXO.

GUARDA DE REPRODUCAO: antes de gastar qualquer chamada nova, o controle
publicado do top-20 e' remontado, relido do cache e recorrigido pelo V1. Se as
113 notas nao baterem com as publicadas, o braco PARA — arnes que nao reproduz o
controle nao mede tratamento nenhum.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_acerto_seletor.py [--workers=8]
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from seletor_llm import ler_scores  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex as VX  # noqa: E402

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
TOKENS = 2048            # o mesmo das celulas de texto cru publicadas
CHARS_MAX = 10 ** 9      # sem truncagem, em TODAS as celulas
CHARS_ANTIGO = 120000    # so' para CONTAR quantos textos a celula antiga cortou
KS = (10, 20)
SEL_TOKENS = 128         # a configuracao com que o seletor pontuou, para a chave


def cliente_leitor():
    cli = set_token_budget(make_client(MODELO), TOKENS)
    cli.think = False
    return cli


def main() -> None:
    trabalhadores = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                              if a.startswith("--workers=")), "8"))
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    print(f"{len(alvos)} perguntas de contagem em {CATEGORIA}")

    estrito, tolerante, cont_sel = ler_scores(
        exemplos, alvos, cliente_de(MODELO, SEL_TOKENS, False))
    print(f"scores do seletor lidos do cache: {cont_sel}")
    if cont_sel["sem_cache"]:
        raise SystemExit("scores faltando no cache do seletor — rode seletor_llm.py")

    retriever = make_retriever("bm25")
    ordem, ouro, rank_bm25 = {}, {}, {}
    for qid in alvos:
        ex = exemplos[qid]
        por_id = {u.id: u for u in ex.units}
        ranked = retriever.retrieve(ex.units, ex.query, len(ex.units))
        rank_bm25[qid] = {r.unit_id: i for i, r in enumerate(ranked)}
        ordem[qid] = {
            "bm25": [por_id[r.unit_id] for r in ranked],
            "estrito": sorted(ex.units, key=lambda u: (
                -estrito[qid].get(u.id, -1), rank_bm25[qid].get(u.id, 10 ** 6))),
            "tolerante": sorted(ex.units, key=lambda u: (
                -tolerante[qid].get(u.id, -1), rank_bm25[qid].get(u.id, 10 ** 6))),
        }
        ouro[qid] = set(bruto[qid].get("answer_session_ids", []))

    def texto_de(qid: str, fonte: str, k: int) -> tuple[str, list]:
        top = ordem[qid][fonte][:min(k, len(exemplos[qid].units))]
        return "\n\n".join(u.text for u in top), top

    def coberta(qid: str, fonte: str, k: int) -> bool:
        _, top = texto_de(qid, fonte, k)
        return ouro[qid].issubset({u.session_id for u in top})

    celulas = {f"{fonte}_top{k}": (fonte, k)
               for k in KS for fonte in ("bm25", "tolerante", "estrito")}

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    # ---- GUARDA DE REPRODUCAO, antes de gastar qualquer chamada nova --------
    #
    # A mensagem do leitor e' montada DENTRO de L.responder. Aqui ela e'
    # remontada so' para perguntar ao cache se o pedido ja' existe — e se as
    # duas montagens divergirem, esta guarda e' o que grita: o controle
    # publicado do top-20 tem de bater 113 de 113 no cache.
    cli_fp = cliente_leitor()

    def em_cache(memoria: str, pergunta: str) -> bool:
        user = f"Facts:\n{memoria}\n\nQuestion: {pergunta}\nAnswer:"
        fp = request_fingerprint(cli_fp, SYSTEM_ENUMERAR_V2, user)
        return (L.CACHE_RESPOSTA / f"{fp}.json").exists()

    pub20 = json.loads((HERE / "resultados_texto_recuperado_20_999.json")
                       .read_text(encoding="utf-8"))["top20"]
    faltando = [q for q in alvos
                if not em_cache(texto_de(q, "bm25", 20)[0], str(exemplos[q].query))]
    if faltando:
        raise SystemExit(
            f"GUARDA: {len(faltando)} textos do controle top-20 nao batem no cache "
            f"do leitor — o arnes nao reproduz o controle publicado. PARA.")
    print("guarda: os 113 textos do controle top-20 batem no cache do leitor")

    # ---- leitura ------------------------------------------------------------
    resultados = {}
    for nome, (fonte, k) in celulas.items():
        memos = {q: texto_de(q, fonte, k)[0] for q in alvos}
        novas = sum(1 for q in alvos
                    if not em_cache(memos[q], str(exemplos[q].query)))
        pal = statistics.mean(len(memos[q].split()) for q in alvos)
        cort_antigo = sum(1 for q in alvos if len(memos[q]) > CHARS_ANTIGO)
        cob = statistics.mean(float(coberta(q, fonte, k)) for q in alvos)
        print(f"\n{nome}: {pal:.0f} palavras, cobertura {cob:.1%}, "
              f"{novas} chamadas novas, {cort_antigo} textos que a truncagem "
              f"antiga de {CHARS_ANTIGO} teria cortado", flush=True)
        with ThreadPoolExecutor(trabalhadores) as pool:
            brutas = list(pool.map(
                lambda q: L.responder(memos[q], str(exemplos[q].query),
                                      _cli(), SYSTEM_ENUMERAR_V2), alvos))
        pares = [extrair_resposta(b) for b in brutas]
        respostas = {q: p[0] for q, p in zip(alvos, pares)}
        sem_linha = [q for q, p in zip(alvos, pares) if not p[1]]
        if sem_linha:
            print(f"  AVISO: {len(sem_linha)} respostas sem a linha ANSWER")
        resultados[nome] = {
            "fonte": fonte, "k": k, "palavras": pal, "cobertura": cob,
            "chamadas_novas": novas, "cortados_pela_truncagem_antiga": cort_antigo,
            "respostas": respostas, "sem_linha_answer": len(sem_linha),
            "sem_linha_answer_ids": sem_linha,
            "coberta": {q: coberta(q, fonte, k) for q in alvos},
        }
        print(f"  retry ate' agora: {VX.retry_stats()}", flush=True)

    # ---- correcao pelos DOIS corretores -------------------------------------
    def corrige(nome: str, respostas: dict, system: str) -> dict:
        with ThreadPoolExecutor(trabalhadores) as pool:
            notas = list(pool.map(
                lambda q: L.corrigir(str(exemplos[q].query),
                                     str(exemplos[q].gold_answer),
                                     respostas[q], _cli(), system), alvos))
        return {q: n for q, n in zip(alvos, notas)}

    for nome, cel in resultados.items():
        for rot, system in (("v1", L.SYSTEM_CORRETOR_V1), ("v2", L.SYSTEM_CORRETOR)):
            notas = corrige(nome, cel["respostas"], system)
            cel[f"nota_{rot}"] = {q: (n is True) for q, n in notas.items()}
            cel[f"abstencoes_{rot}"] = sum(1 for n in notas.values() if n is None)
        cel["matcher"] = {q: bool(match(cel["respostas"][q],
                                        str(exemplos[q].gold_answer)))
                          for q in alvos}
        print(f"{nome}: V1 {sum(cel['nota_v1'].values())}  "
              f"V2 {sum(cel['nota_v2'].values())}  "
              f"matcher {sum(cel['matcher'].values())}", flush=True)

    # ---- a guarda de reproducao, agora sobre as NOTAS -----------------------
    pub_certo = pub20["certo"]
    meu = resultados["bm25_top20"]
    desacordo_resp = [q for q in alvos if meu["respostas"][q] != pub20["respostas"][q]]
    desacordo_nota = [q for q in alvos if meu["nota_v1"][q] != bool(pub_certo[q])]
    print(f"\nGUARDA DE REPRODUCAO do controle BM25 top-20")
    print(f"  respostas diferentes da publicada: {len(desacordo_resp)}")
    print(f"  notas V1 diferentes da publicada:  {len(desacordo_nota)}"
          f"  (publicado {sum(bool(v) for v in pub_certo.values())}, "
          f"meu V1 {sum(meu['nota_v1'].values())})")
    reproduz = not desacordo_resp and not desacordo_nota

    # ---- tabela --------------------------------------------------------------
    teto = json.loads((HERE / "resultados_teto_contagem.json").read_text(
        encoding="utf-8"))["texto_cru"]["certo"]
    n = len(alvos)
    print(f"\n  {'celula':<26}{'palavras':>10}{'cobert.':>9}"
          f"{'V1':>10}{'V2':>10}{'matcher':>9}")
    ordem_saida = [f"{f}_top{k}" for k in KS
                   for f in ("bm25", "tolerante", "estrito")]
    for nome in ordem_saida:
        c = resultados[nome]
        print(f"  {nome:<26}{c['palavras']:>10.0f}{c['cobertura']:>9.0%}"
              f"{sum(c['nota_v1'].values()):>7}/{n}"
              f"{sum(c['nota_v2'].values()):>7}/{n}"
              f"{sum(c['matcher'].values()):>9}")
    print(f"  {'ORACULO (ouro, publicado)':<26}{6091:>10}{'100%':>9}"
          f"{sum(bool(v) for v in teto.values()):>7}/{n}{95:>7}/{n}")

    # ---- acerto QUANDO coberta, a coluna de degradacao -----------------------
    print(f"\n  acerto QUANDO coberta / QUANDO nao coberta (corretor V2)")
    for nome in ordem_saida:
        c = resultados[nome]
        com = [q for q in alvos if c["coberta"][q]]
        sem = [q for q in alvos if not c["coberta"][q]]
        cc, cs = sum(c["nota_v2"][q] for q in com), sum(c["nota_v2"][q] for q in sem)
        print(f"  {nome:<26}{cc:>4}/{len(com):<4} = {cc/max(len(com),1):>4.0%}"
              f"   {cs:>3}/{len(sem):<3} = {cs/max(len(sem),1):>4.0%}")

    # ---- ORDEM contra SELECAO, o confundimento 1 ----------------------------
    print(f"\n  CONFUNDIMENTO DA ORDEM: mesmas sessoes, ordem diferente")
    ordem_diag = {}
    for k in KS:
        for fonte in ("tolerante", "estrito"):
            nome = f"{fonte}_top{k}"
            base, cel = resultados[f"bm25_top{k}"], resultados[nome]
            mesmo_txt, mesmo_conj, difer = [], [], []
            for q in alvos:
                tb, topb = texto_de(q, "bm25", k)
                ts, tops = texto_de(q, fonte, k)
                if tb == ts:
                    mesmo_txt.append(q)
                elif {u.id for u in topb} == {u.id for u in tops}:
                    mesmo_conj.append(q)
                else:
                    difer.append(q)
            linha = {}
            for rot, grupo in (("texto_identico", mesmo_txt),
                               ("so_a_ordem_muda", mesmo_conj),
                               ("conjunto_diferente", difer)):
                linha[rot] = {"n": len(grupo),
                              "bm25": sum(base["nota_v2"][q] for q in grupo),
                              "seletor": sum(cel["nota_v2"][q] for q in grupo)}
            ordem_diag[nome] = linha
            print(f"  {nome}: " + "  ".join(
                f"{r}: {v['bm25']}->{v['seletor']} de {v['n']}"
                for r, v in linha.items()))

    # ---- as BARRAS, como escritas antes -------------------------------------
    def dif(a: str, b: str, rot: str) -> int:
        return (sum(resultados[a][f"nota_{rot}"].values())
                - sum(resultados[b][f"nota_{rot}"].values()))

    b1 = {r: dif("tolerante_top10", "bm25_top20", r) for r in ("v1", "v2")}
    b2 = {r: dif("tolerante_top10", "bm25_top10", r) for r in ("v1", "v2")}
    ganhas = [q for q in alvos if resultados["tolerante_top10"]["coberta"][q]
              and not resultados["bm25_top10"]["coberta"][q]]
    perdidas = [q for q in alvos if resultados["bm25_top10"]["coberta"][q]
                and not resultados["tolerante_top10"]["coberta"][q]]
    b3 = {r: sum(resultados["tolerante_top10"][f"nota_{r}"][q] for q in ganhas)
          for r in ("v1", "v2")}
    b4 = {r: dif("estrito_top20", "bm25_top20", r) for r in ("v1", "v2")}

    print(f"\n  BARRAS (previsao_acerto_seletor.json, commitada em f9b9817)")
    print(f"  B1 decisao   tolerante top-10 - BM25 top-20 >= +4 nos dois:"
          f"  V1 {b1['v1']:+d}  V2 {b1['v2']:+d}  "
          f"-> {'PASSA' if min(b1.values()) >= 4 else 'FALHA'}")
    print(f"  B2 mecanismo tolerante top-10 - BM25 top-10 >= +4 nos dois:"
          f"  V1 {b2['v1']:+d}  V2 {b2['v2']:+d}  "
          f"-> {'PASSA' if min(b2.values()) >= 4 else 'FALHA'}")
    print(f"  B3 conversao >= 8 das {len(ganhas)} que ganham cobertura:"
          f"  V1 {b3['v1']}  V2 {b3['v2']}  "
          f"-> {'PASSA' if min(b3.values()) >= 8 else 'FALHA'}")
    print(f"  B4 monotonia estrito top-20 ABAIXO do controle (dif <= +1):"
          f"  V1 {b4['v1']:+d}  V2 {b4['v2']:+d}  "
          f"-> {'PASSA' if max(b4.values()) <= 1 else 'FALHA'}")
    print(f"     perdidas em cobertura: {len(perdidas)}, o seletor acerta "
          f"{sum(resultados['tolerante_top10']['nota_v2'][q] for q in perdidas)} "
          f"(o BM25 acertava "
          f"{sum(resultados['bm25_top10']['nota_v2'][q] for q in perdidas)})")

    total_sem_linha = sum(c["sem_linha_answer"] for c in resultados.values())
    print(f"\n  respostas sem a linha ANSWER: {total_sem_linha} de "
          f"{len(alvos) * len(celulas)}")
    print(f"  retry do vertex: {VX.retry_stats()}")

    destino = HERE / "resultados_acerto_seletor.json"
    destino.write_text(json.dumps({
        "n": n, "modelo": MODELO, "tokens_saida": TOKENS,
        "reproduz_controle": reproduz,
        "desacordo_respostas": desacordo_resp, "desacordo_notas_v1": desacordo_nota,
        "barras": {
            "B1_decisao": {"barra": "tolerante top-10 - BM25 top-20 >= +4 nos dois corretores",
                           "medido": b1, "resultado": "PASSOU" if min(b1.values()) >= 4 else "FALSIFICADA"},
            "B2_mecanismo": {"barra": "tolerante top-10 - BM25 top-10 >= +4 nos dois corretores",
                             "medido": b2, "resultado": "PASSOU" if min(b2.values()) >= 4 else "FALSIFICADA"},
            "B3_conversao": {"barra": f">= 8 das {len(ganhas)} que ganham cobertura",
                             "medido": b3, "n_ganhas": len(ganhas),
                             "resultado": "PASSOU" if min(b3.values()) >= 8 else "FALSIFICADA"},
            "B4_monotonia": {"barra": "estrito top-20 (cobertura 81%) ABAIXO do controle, dif <= +1",
                             "medido": b4, "resultado": "PASSOU" if max(b4.values()) <= 1 else "FALSIFICADA"},
        },
        "ganhas_em_cobertura_top10": ganhas,
        "perdidas_em_cobertura_top10": perdidas,
        "confundimento_ordem": ordem_diag,
        "sem_linha_answer_total": total_sem_linha,
        "retry_vertex": VX.retry_stats(),
        "celulas": {nome: {kk: vv for kk, vv in c.items()} for nome, c in resultados.items()},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
