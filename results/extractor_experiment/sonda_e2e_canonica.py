#!/usr/bin/env python3
"""A PASSADA UNICA do sistema canonico — as 500, uma rodada, uma regua.

O estado canonico (461/500, estado_atual.py) e' um ENVELOPE: uniao de celulas
de quatro sondas, rotas conferidas contra o roteador real. A distincao que
2688ca8 declarou importante — "todo estado publicado antes era envelope" —
nunca foi fechada para ele: nao existe uma rodada UNICA do sistema com as
configs canonicas. Este script a faz, e a hipotese e' que ela sai quase toda
do cache: cada memoria e' montada pela FUNCAO DA SONDA DE ORIGEM, importada
(licao do repositorio: montar a string em dois lugares e' como se le o cache
errado em silencio), entao o fingerprint de cada pedido ja' tem resposta paga.

AS CONFIGS CANONICAS, por rota (as fontes de estado_atual.py):
  temporal      memoria_k(k=0) de sonda_k_temporal — acervo DATADO, BM25
  contagem      memoria_acervo de sonda_acervo_rotas — acervo na ordem densa
  recomendacao  memoria_acervo — acervo na ordem BM25
  tronco        memoria_acervo — acervo na ordem BM25
  ku            fatos (extract_uniao) + acervo datado, leitor SYSTEM_KU +
                LICENCA_V3 — a celula --combinado de sonda_licenca_ku

Leitores: S.LEITOR por rota (licenca na contagem, recomendacao v2). Corretor:
o OFICIAL do LongMemEval (S.corrigir_oficial) — a regua do canonico e dos
alvos da Mastra, NAO a V3 do relatorio de exploracao.

GUARDAS: dry-run conta cache-hits ANTES (a previsao manda PARAR e reportar se
o cache nao casar, em vez de pagar uma e2e as cegas); vazias e sem-nota
reportados; perguntas sem memoria (sem datas alinhadas / extracao ausente)
contam como ERRO, nunca somem. Comparacao por pergunta contra
resultados_estado_atual.json, com viradas por rota.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_e2e_canonica.py [--dry]
"""
from __future__ import annotations

import collections
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
import sistema_ku as KU  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from foco_data import memoria_focada  # noqa: E402
from integrar_busca_ausencia import regra  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_acervo_rotas import memoria_acervo  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402
from sonda_ku_acervo import CHARS_MAX as KU_CHARS_MAX  # noqa: E402
from sonda_ku_acervo import acervo_datado  # noqa: E402
from sonda_leitor_ku import SYSTEM_KU  # noqa: E402
from sonda_licenca_v3 import LICENCA_V3  # noqa: E402
from sonda_enumerar import extrair_resposta  # noqa: E402

from scene_memory import datasets  # noqa: E402

CANONICO = HERE / "resultados_estado_atual.json"
BRUTO = HERE.parents[1] / "data" / "lme_raw" / "longmemeval_s.json"
TOKENS_KU = 8192

# O RE-ROTEIO TEMPORAL (2026-08-04 (3), previsao_reroteio_temporal.json):
# formas temporais que o gatilho original nao pegava e que morriam no tronco
# sem datas. Precedencia maxima, como o TEMPORAL.
import re as _re_rot
EXTRA_TEMPORAL = _re_rot.compile("|".join([
    r"\bwhen did i\b",
    r"\bhow old was i\b",
    r"\b(past|last) weekend\b",
    r"\bon (christmas|valentine's? day|thanksgiving|halloween|new year's?)\b",
]), _re_rot.I)


def memoria_recomendacao_datada(exemplo, cru_item):
    """acervo BM25 da rota recomendacao com [data] por sessao e Today."""
    from scene_memory.retrieve.base import make as make_retriever  # noqa: PLC0415
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, len(exemplo.units))]
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    blocos = [f"Today: {hoje}"] + [
        f"[{str(datas[u.ts]).split(' (')[0]}]\n{u.text}" for u in top]
    return "\n\n".join(blocos)[:700000], False


def montar() -> tuple[dict, dict, dict, list, dict]:
    """(memorias, rotas, exemplos, fora, cru) das 500 — zero chamada de LEITOR.

    A extracao de fatos do KU le' o proprio cache; com ele pago, zero rede.
    """
    exemplos, notas, cru = carregar()
    denso = S.Denso()
    memorias, rotas, fora = {}, {}, []

    for q in sorted(notas):
        r = S.rota(str(exemplos[q].query))
        if r != "temporal" and EXTRA_TEMPORAL.search(str(exemplos[q].query)):
            r = "temporal"
        rotas[q] = r
        if r == "temporal":
            # FOCO POR DATA (2026-08-04 (4), foco_data.py): ancora computavel
            # + janela <= cap do instrumento sintetico -> memoria focada.
            m_foco = memoria_focada(exemplos[q], cru[q])
            m = (m_foco, False) if m_foco is not None else memoria_k(
                exemplos[q], cru[q], 0)
        elif r == "recomendacao":
            # MERGE DE DOIS REGIMES (2026-08-04 (6)): a memoria base e' a SEM
            # datas (rascunho A); o render datado vira o rascunho B e a fusao
            # acontece no responder.
            m = memoria_acervo(r, exemplos[q], denso)
        else:
            m = memoria_acervo(r, exemplos[q], denso)
        if m is None:
            fora.append(q)
            continue
        memorias[q] = m[0]

    ku_ex = {e.id: e for e in datasets.load("lme_ku_s")}
    cru_s = {i["question_id"]: i
             for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    cli_ex = cliente_de(KU.MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob(
        "cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    for q, exemplo in sorted(ku_ex.items()):
        rotas[q] = "ku"
        item = cru_s.get(q, {})
        acervo = acervo_datado(exemplo, item)
        fatos = KU.memoria_ku(exemplo, item, cli_ex, mod, diretorio, "fatos")
        if acervo is None or fatos is None:
            fora.append(q)
            continue
        memorias[q] = (fatos + "\n---\n" + acervo[0])[:KU_CHARS_MAX]

    exemplos.update(ku_ex)
    return memorias, rotas, exemplos, fora, cru


SYSTEM_MERGE = (
    "You are finalizing a recommendation for the user. Below are two drafts "
    "built from the user's own history. Write ONE final answer in at most "
    "three sentences that keeps the SPECIFIC personal details from BOTH "
    "drafts that fit the request — the named objects, ingredients, plans, "
    "constraints and stated preferences — and avoids anything the user said "
    "they do not want. Do NOT add generic advice that any person would get.")


def pedido_de(rota: str, memoria: str, pergunta: str):
    """(cliente, system) do pedido canonico desta rota — um lugar so'."""
    if rota == "ku":
        return S.cliente(TOKENS_KU, True), SYSTEM_KU + LICENCA_V3
    cli, system, _user = S.pedido(rota, memoria, pergunta)
    return cli, system


def main() -> None:
    dry = "--dry" in sys.argv
    memorias, rotas, exemplos, fora, cru = montar()
    qids = sorted(memorias)
    print(f"{len(qids)} perguntas com memoria, {len(fora)} fora "
          f"(contam como erro): {fora}")

    hits = 0
    for q in qids:
        cli, system = pedido_de(rotas[q], memorias[q], str(exemplos[q].query))
        user = L.user_leitor(memorias[q], str(exemplos[q].query))
        hits += L._cache(L.CACHE_RESPOSTA, cli, system, user).exists()
    print(f"cache do leitor: {hits}/{len(qids)} pagos, "
          f"{len(qids) - hits} chamadas novas")
    if dry:
        return

    # O GATE DE AUSENCIA na rota temporal (politica B integrada em 2026-08-04,
    # previsao_ausencia_temporal.json): onde a regra dispara, 'not mentioned'
    # SEM leitor. Computado antes da rodada para ficar visivel no log.
    # PRECEDENCIA: o foco por data vem ANTES do gate de entidade — a ancora
    # computavel prova que o PERIODO existe no acervo; a ausencia da palavra
    # ('Valentine') nao e ausencia do evento naquele dia. E' a ordem das
    # celulas integradas.
    focadas = {q for q in qids if rotas[q] == "temporal"
               and memoria_focada(exemplos[q], cru[q]) is not None}
    gateadas = {q for q in qids if rotas[q] == "temporal"
                and q not in focadas and regra(exemplos[q])}
    print(f"foco por data: {len(focadas)}; gate de ausencia: "
          f"{len(gateadas)} disparos")

    # A RECUSA VERIFICADA na rota contagem (2026-08-04 (2),
    # previsao_recusa_verificada_datada.json): recusa so' vale confirmada pelo
    # gate com sintagmas; nao-confirmada e' re-perguntada na config temporal
    # DATADA, e se a re-pergunta tambem recusar, a recusa original fica.
    from busca_ausencia import extrai, acervo_texto, presente_janela  # noqa: PLC0415
    import re as _re  # noqa: PLC0415
    from sonda_k_temporal import memoria_k as _memoria_k  # noqa: PLC0415
    REC = _re.compile(r"not mentioned|do not mention|does not mention|"
                      r"not enough|cannot determine|no record", _re.I)

    def _confirmada(q: str) -> bool:
        acervo = acervo_texto(exemplos[q].units, False)
        return any(e.tipo in {"aspas", "proprio", "sintagma"}
                   and not presente_janela(e.texto, acervo, 8)
                   for e in extrai(str(exemplos[q].query), True, False))

    def responder(q: str) -> str:
        if q in gateadas:
            return "not mentioned"
        cli, system = pedido_de(rotas[q], memorias[q], str(exemplos[q].query))
        bruto = L._chamar(L.CACHE_RESPOSTA, cli, system,
                          L.user_leitor(memorias[q], str(exemplos[q].query)))
        if rotas[q] == "recomendacao":
            # MERGE DE DOIS REGIMES (2026-08-04 (6)): rascunho sem datas
            # (memoria padrao, este bruto) + rascunho datado + fusao.
            rascunho_a = (bruto or "").strip()
            m2 = memoria_recomendacao_datada(exemplos[q], cru[q])
            if m2 is None:
                return rascunho_a
            cli2, system2 = pedido_de("recomendacao", m2[0], str(exemplos[q].query))
            rascunho_b = (L._chamar(L.CACHE_RESPOSTA, cli2, system2,
                          L.user_leitor(m2[0], str(exemplos[q].query))) or "").strip()
            user_m = (f"Request: {exemplos[q].query}\n\n"
                      f"Draft A:\n{rascunho_a}\n\n"
                      f"Draft B:\n{rascunho_b}\n\nFinal answer:")
            cli3 = S.cliente(8192, True)
            return (L._chamar(L.CACHE_RESPOSTA, cli3, SYSTEM_MERGE, user_m)
                    or "").strip()
        if rotas[q] != "contagem":
            return (bruto or "").strip()
        resposta = extrair_resposta(bruto)[0]
        if not REC.search(resposta or "") or _confirmada(q):
            return resposta
        m = _memoria_k(exemplos[q], cru[q], 0)
        if m is None:
            return resposta
        cli2, system2 = pedido_de("temporal", m[0], str(exemplos[q].query))
        nova = (L._chamar(L.CACHE_RESPOSTA, cli2, system2,
                          L.user_leitor(m[0], str(exemplos[q].query)))
                or "").strip()
        return resposta if REC.search(nova) else nova

    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(responder, qids)))

    cru_cat = {i["question_id"]: i["question_type"]
               for i in json.loads(BRUTO.read_text(encoding="utf-8"))}
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(
                juiz, cru_cat.get(q, "knowledge-update"), q,
                str(exemplos[q].query), str(exemplos[q].gold_answer),
                respostas[q]), qids)))
    for q in fora:
        certo[q] = False

    vazias = sum(1 for r in respostas.values() if not r)
    total = sum(bool(v) for v in certo.values())
    bruto_canonico = json.loads(CANONICO.read_text(encoding="utf-8"))
    canonico = bruto_canonico["perguntas"]
    envelope = sum(bool(v["certo"]) for v in canonico.values())

    print(f"\nguarda: vazias {vazias}")
    print(f"\nPASSADA UNICA: {total}/{len(certo)}   "
          f"envelope canonico: {envelope}/500")
    viradas = collections.Counter()
    detalhe = []
    for q in sorted(certo):
        e, p = bool(canonico[q]["certo"]), bool(certo[q])
        if e != p:
            viradas[(rotas.get(q, "?"), "perdeu" if e else "ganhou")] += 1
            detalhe.append(f"  {q} {rotas.get(q)} "
                           f"{'envelope' if e else 'passada'} certa")
    print(f"viradas contra o envelope: {sum(viradas.values())}")
    for (r, lado), n in sorted(viradas.items()):
        print(f"  {r:<14}{lado}: {n}")
    for linha in detalhe[:40]:
        print(linha)

    por_cat = collections.Counter()
    n_cat = collections.Counter()
    for q, v in certo.items():
        c = cru_cat.get(q, "knowledge-update")
        n_cat[c] += 1
        por_cat[c] += bool(v)
    print(f"\n{'categoria':<28}{'passada':>10}{'envelope':>10}")
    env_cat = collections.Counter()
    for q, d in canonico.items():
        env_cat[d["categoria"]] += bool(d["certo"])
    for c in sorted(n_cat):
        print(f"{c:<28}{f'{por_cat[c]}/{n_cat[c]}':>10}{env_cat[c]:>10}")

    (HERE / "resultados_e2e_canonica.json").write_text(json.dumps({
        "total": total, "n": len(certo), "envelope": envelope,
        "cache_hits_antes": hits, "chamadas_novas": len(qids) - hits,
        "vazias": vazias, "fora": fora,
        "viradas": {f"{r}:{lado}": n for (r, lado), n in viradas.items()},
        "certo": {q: bool(v) for q, v in certo.items()},
        "respostas": respostas, "rotas": rotas,
        "por_categoria": {c: [por_cat[c], n_cat[c]] for c in n_cat},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nescrito em resultados_e2e_canonica.json")


if __name__ == "__main__":
    main()
