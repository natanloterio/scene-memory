#!/usr/bin/env python3
"""O estado ATUAL do sistema, por pergunta, num arquivo so'. 500 perguntas.

POR QUE ISTO EXISTE — e' conserto de uma armadilha, nao conveniencia.

`resultados_sistema.json` tem o nome mais obvio da pasta e NAO e' o estado
atual: ele e' a reconstrucao verificavel da configuracao ANTERIOR, 375/422.
Quem o usa como linha de base mede contra um sistema que ja' nao existe e
publica um delta inflado — 86 pontos inflado, no caso. Isso aconteceu de
verdade nesta bancada, em 2026-08-03, na avaliacao do braco de verificacao de
ausencia por busca: o pote foi calculado contra 375 antes de alguem notar.

O estado real de hoje (461/500) esta espalhado por tres arquivos, cada um
escrito por uma sonda diferente, nenhum deles com "sistema" no nome:

  resultados_k_temporal.json  ["k0"]          rota temporal,     129 perguntas
  resultados_acervo_rotas.json ["tronco"]     rota tronco,       128
                               ["contagem"]   rota contagem,     135
                               ["recomendacao"]                   30
  resultados_ku_combinado.json                knowledge-update,   78

Montar essa uniao a mao em cada analise foi o que produziu o erro. Agora se
importa: `from estado_atual import carregar` devolve tudo pronto.

O QUE `resultados_sistema.json` AINDA SERVE: o campo `rotas`. Conferido — as
422 rotas dele batem com esta uniao, zero divergencias. O que nao serve e'
`certo` e `respostas` como linha de base.

DUAS CONFIGURACOES DEFENSAVEIS, e as duas ficam registradas porque a escolha
entre elas nao e' obvia:

  flash em temporal   461/500, TRES indicadores superados   <- a base daqui
  pro em temporal     460/500, QUATRO indicadores superados

A segunda troca uma pergunta do total por um indicador: `15745da0_abs` e'
categoria single-session-user e vira, levando user de 67 (empate) para 68
(supera), enquanto temporal cai de 116 para 114. A base deste arquivo e' a
primeira, porque maximiza o total e usa um modelo so'; a variante vai medida ao
lado, CALCULADA de `resultados_pro_acervo.json` e nao transcrita a mao.

A GUARDA. Se a soma nao der 461/500, se uma categoria sair do esperado, se uma
pergunta aparecer em duas fontes, se faltar pergunta do dataset ou se a
variante pro nao bater, este script LEVANTA e nao escreve. Arquivo canonico que
sai errado em silencio e' pior que nao ter arquivo — a armadilha voltaria com
um selo de canonico. Quando o sistema melhorar de verdade, as constantes
ESPERADO_* mudam junto, no mesmo commit que produziu a melhora, e a mudanca
fica visivel no diff.

Uso: /home/loterio/anaconda3/bin/python3 .../estado_atual.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from scene_memory import datasets  # noqa: E402

SAIDA = HERE / "resultados_estado_atual.json"
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"

# de onde vem cada nota: (arquivo, celula, rota)
# 2026-08-04: a rota temporal ganhou o GATE DE AUSENCIA (politica B de
# bb98bb1, integrada em resultados_ausencia_temporal.json com os 4 disparos
# julgados de verdade): k0 + 'not mentioned' onde a regra dispara.
FONTES = [
    ("resultados_ausencia_temporal.json", None, "temporal"),
    ("resultados_tronco_reroteado.json", None, "tronco"),
    ("resultados_contagem_vetada.json", None, "contagem"),
    ("resultados_recomendacao_merge_celula.json", None, "recomendacao"),
    ("resultados_ku_combinado.json", None, "ku"),
]
VARIANTE_PRO = ("resultados_pro_acervo.json", None, "temporal")

# a concorrencia (Mastra com gpt-5-mini). Superar exige +1 sobre estes.
# preference vale 30 de 30, que e' o TETO do benchmark: la' so' da' para empatar.
ALVO = {"multi-session": 116, "single-session-assistant": 53,
        "single-session-user": 67, "single-session-preference": 30,
        "temporal-reasoning": 127, "knowledge-update": 75}
TETO_DO_BENCHMARK = {"single-session-preference"}

# a guarda. Muda junto com o sistema, no mesmo commit da melhora.
# 2026-08-04: 461 -> 465 com o gate de ausencia na rota temporal (+4 _abs,
# nenhuma outra nota tocada — previsao_ausencia_temporal.json).
# 2026-08-04 (2): 465 -> 470 com a RECUSA VERIFICADA na rota contagem
# (previsao_recusa_verificada_datada.json): +5, user SUPERA (68).
# 2026-08-04 (3): 470 -> 473 com o RE-ROTEIO TEMPORAL no tronco
# (previsao_reroteio_temporal.json): +3, zero perdas, temporal 126.
# 2026-08-04 (4): 473 -> 475 com o FOCO POR DATA (foco_data.py, cap 0.9
# do instrumento SINTETICO — previsao_foco_data_v3.json): temporal 128
# SUPERA a Mastra.
# 2026-08-04 (5): 475 -> 476 com a rota recomendacao DATADA, integrada
# sob o instrumento de votacao (unanimidade 5/5 nos 60 pares): preference
# 28 -> 29, a 1 do teto do benchmark.
# 2026-08-04 (6): 476 -> 477 com o MERGE DE DOIS REGIMES na recomendacao
# (unanime 5/5 nos 30): preference 30/30 EMPATA O TETO DO BENCHMARK — a
# META (superar a Mastra em todos os indicadores) esta COMPLETA.
ESPERADO_TOTAL = 477
ESPERADO_N = 500
ESPERADO_CATEGORIA = {
    "multi-session": 119, "single-session-assistant": 56,
    "single-session-user": 68, "single-session-preference": 30,
    "temporal-reasoning": 128, "knowledge-update": 76,
}
# 2026-08-04 (2): a variante move junto com o veto da contagem (+5):
# 460 -> 465, user 68 -> 69, temporal 114 -> 117.
# 2026-08-04 (4): a variante troca a fonte temporal inteira, entao so o
# ganho do TRONCO (f420262d) a move: 468 -> 469. A guarda pegou a conta
# de cabeca errada (+2) antes de escrever — e' para isso que ela existe.
# 2026-08-04 (6): move junto com o merge (+1): 470 -> 471.
ESPERADO_VARIANTE_PRO = {"total": 471, "single-session-user": 69,
                         "temporal-reasoning": 121, "superados": 4}


def _celula(arquivo: str, celula: str | None) -> dict:
    bruto = json.loads((HERE / arquivo).read_text(encoding="utf-8"))
    return bruto[celula] if celula else bruto


def _categorias() -> dict[str, str]:
    """categoria de cada pergunta, do JSON bruto do benchmark."""
    return {i["question_id"]: i["question_type"]
            for i in json.loads(BRUTO.read_text(encoding="utf-8"))}


def carregar(fontes=FONTES) -> dict[str, dict]:
    """{qid: {certo, resposta, rota, categoria, origem}} para as 500."""
    cru = _categorias()
    do_dataset = {e.id for nome in ("lme_heldout_s", "lme_ku_s")
                  for e in datasets.load(nome)}

    estado: dict[str, dict] = {}
    for arquivo, celula, rota in fontes:
        dados = _celula(arquivo, celula)
        respostas = dados.get("respostas", {})
        for qid, certo in dados["certo"].items():
            if qid in estado:
                raise ValueError(
                    f"{qid} aparece em duas fontes: {estado[qid]['origem']} "
                    f"e {arquivo}[{celula}]. As fontes deveriam ser disjuntas.")
            estado[qid] = {
                "certo": bool(certo),
                "resposta": respostas.get(qid, ""),
                "rota": rota,
                "categoria": cru.get(qid, "knowledge-update"),
                "origem": f"{arquivo}[{celula}]" if celula else arquivo,
            }
    faltam = sorted(do_dataset - set(estado))
    if faltam:
        raise ValueError(f"{len(faltam)} perguntas do dataset sem nota: "
                         f"{faltam[:5]}")
    return estado


def _por_categoria(estado):
    certo, n = collections.Counter(), collections.Counter()
    for v in estado.values():
        certo[v["categoria"]] += v["certo"]
        n[v["categoria"]] += 1
    return certo, n


def confere(estado: dict[str, dict]) -> dict:
    """levanta se o estado nao for o esperado. Devolve os totais se for."""
    problemas = []
    if len(estado) != ESPERADO_N:
        problemas.append(f"n = {len(estado)}, esperado {ESPERADO_N}")

    cat_certo, cat_n = _por_categoria(estado)
    total = sum(cat_certo.values())
    if total != ESPERADO_TOTAL:
        problemas.append(f"total = {total}, esperado {ESPERADO_TOTAL}")
    for c, esperado in ESPERADO_CATEGORIA.items():
        if cat_certo[c] != esperado:
            problemas.append(f"{c} = {cat_certo[c]}, esperado {esperado}")
    if set(cat_n) != set(ESPERADO_CATEGORIA):
        problemas.append(f"categorias = {sorted(cat_n)}, "
                         f"esperado {sorted(ESPERADO_CATEGORIA)}")

    if problemas:
        raise ValueError(
            "estado atual NAO bate o esperado; nada foi escrito.\n  "
            + "\n  ".join(problemas)
            + "\n\nSe o sistema melhorou de verdade, atualize ESPERADO_TOTAL e "
              "ESPERADO_CATEGORIA em estado_atual.py NO MESMO COMMIT da "
              "melhora. Se nao melhorou, alguma fonte mudou por baixo.")

    return {"total": [total, len(estado)],
            "por_categoria": {c: [cat_certo[c], cat_n[c]]
                              for c in sorted(cat_n)}}


def variante_pro() -> dict:
    """a configuracao alternativa, calculada da fonte e conferida tambem."""
    fontes = [VARIANTE_PRO] + [f for f in FONTES if f[2] != "temporal"]
    estado = carregar(fontes)
    cat_certo, _ = _por_categoria(estado)
    total = sum(cat_certo.values())
    superados = [c for c in sorted(cat_certo) if cat_certo[c] > ALVO[c]]
    medido = {"total": total,
              "single-session-user": cat_certo["single-session-user"],
              "temporal-reasoning": cat_certo["temporal-reasoning"],
              "superados": len(superados)}
    if medido != ESPERADO_VARIANTE_PRO:
        raise ValueError(
            f"variante pro nao bate: {medido} contra {ESPERADO_VARIANTE_PRO}; "
            "nada foi escrito.")
    return {"onde": VARIANTE_PRO[0], "total": total,
            "por_categoria": {c: cat_certo[c] for c in sorted(cat_certo)},
            "superados": superados,
            "troca": "uma pergunta do total por um indicador: 15745da0_abs e' "
                     "single-session-user e vira, levando user de 67 (empate) "
                     "para 68 (supera); temporal cai de 116 para 114"}


def situacao(certo: int, categoria: str) -> str:
    d = certo - ALVO[categoria]
    if categoria in TETO_DO_BENCHMARK:
        return "empata (teto)" if d >= 0 else f"faltam {-d} p/ empatar"
    return "supera" if d > 0 else ("iguala" if d == 0 else f"faltam {-d}")


def main() -> None:
    estado = carregar()
    totais = confere(estado)
    pro = variante_pro()

    cab = f"{'categoria':<28}{'acerto':>10}{'alvo':>7}{'situacao':>20}"
    print(cab)
    print("-" * len(cab))
    for c, (certo, n) in totais["por_categoria"].items():
        print(f"{c:<28}{f'{certo}/{n}':>10}{ALVO[c]:>7}"
              f"{situacao(certo, c):>20}")
    t, n = totais["total"]
    print(f"{'TOTAL':<28}{f'{t}/{n}':>10}{sum(ALVO.values()):>7}")

    por_rota = collections.Counter()
    n_rota = collections.Counter()
    for v in estado.values():
        por_rota[v["rota"]] += v["certo"]
        n_rota[v["rota"]] += 1
    print(f"\n{'rota':<16}{'acerto':>10}   origem")
    origem = {v["rota"]: v["origem"] for v in estado.values()}
    for r in sorted(n_rota):
        print(f"{r:<16}{f'{por_rota[r]}/{n_rota[r]}':>10}   {origem[r]}")

    print(f"\nvariante pro em temporal: {pro['total']}/500, "
          f"{len(pro['superados'])} superados ({', '.join(pro['superados'])})")

    SAIDA.write_text(json.dumps({
        "o_que_e": "estado atual do sistema, por pergunta, nas 500. "
                   "NAO use resultados_sistema.json como linha de base: "
                   "ele e' a configuracao anterior, 375/422.",
        "gerado_por": "estado_atual.py",
        "guarda": {"total": ESPERADO_TOTAL,
                   "por_categoria": ESPERADO_CATEGORIA,
                   "variante_pro": ESPERADO_VARIANTE_PRO,
                   "efeito": "o script levanta e nao escreve se nao bater"},
        "alvo_da_concorrencia": ALVO,
        "totais": totais,
        "superados": [c for c, (certo, _) in totais["por_categoria"].items()
                      if certo > ALVO[c]],
        "por_rota": {r: [por_rota[r], n_rota[r]] for r in sorted(n_rota)},
        "variante_pro_em_temporal": pro,
        "perguntas": {q: estado[q] for q in sorted(estado)},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n-> {SAIDA.name}  ({len(estado)} perguntas)")


if __name__ == "__main__":
    main()
