#!/usr/bin/env python3
"""Re-corrige TODOS os bracos publicados com o corretor novo e mede o quanto
cada numero ja' publicado se move.

A previsao esta em previsao_corretor_pergunta.json, commitada ANTES de rodar.

O que muda no corretor e' UMA coisa: a chave do interruptor sai da forma do
GABARITO e vai para a forma da PERGUNTA. O porque esta no comentario de
SYSTEM_CORRETOR em leitor.py, com os dois furos localizados no dado.

Tres escolhas de desenho, todas para o numero nao virar folclore:

1. O "ANTES" NAO E' RE-MEDIDO. E' o booleano que ja' esta publicado dentro de
   cada resultados_*.json. Foi verificado contra o cache do corretor V1 em 5707
   gradings e bateu em 5707 — re-chamar o V1 so' acrescentaria ruido de juiz a
   um numero que ja' existe.

2. ZERO CHAMADA DE LEITOR. O texto de cada resposta ja' esta nos arquivos. Quem
   nao guardou o texto (resultados_varredura_k.json) fica de fora e vai DITO na
   saida, nao omitido.

3. AS DUAS DIRECOES DE VIRADA SAO CONTADAS SEPARADAS. Saldo liquido esconde um
   corretor que conserta doze e quebra onze — que e' literalmente o que o braco
   da citacao fez nesta bancada.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/recorrigir.py
"""
from __future__ import annotations

import collections
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from coletar_bracos import bracos, sem_texto  # noqa: E402

from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402

RECUSAS = ("i don't know", "i do not know", "not mentioned", "no information",
           "cannot determine", "not specified")

_local = threading.local()
_motivos: collections.Counter = collections.Counter()
_lock = threading.Lock()


def _cli():
    if not hasattr(_local, "c"):
        _local.c = L.cliente_leitor()
    return _local.c


def _corrigir_novo(pergunta: str, gold: str, resposta: str) -> bool | None:
    """Nota do corretor NOVO, contabilizando o finish_reason de cada chamada.

    Truncagem e' guarda: se o modelo bater em MAX_TOKENS a resposta sai cortada,
    o parser falha e a nota vira abstencao — que e' indistinguivel de "o juiz se
    recusou a julgar" se ninguem contar o motivo. Por isso o motivo e' contado
    aqui e reportado sempre, mesmo quando e' zero.
    """
    cliente = _cli()
    user = L.user_corretor(pergunta, gold, resposta)
    caminho = L._cache(L.CACHE_NOTA, cliente, L.SYSTEM_CORRETOR, user)
    if caminho.exists():
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        # o motivo GRAVADO, nao "CACHE": trocar o motivo por "veio do cache"
        # apagaria justamente a evidencia de truncagem que a licao 5 manda olhar
        with _lock:
            _motivos[dados.get("finish_reason") or "SEM_MOTIVO_GRAVADO"] += 1
        return L.nota_de(dados["texto"])
    texto = cliente.complete(L.SYSTEM_CORRETOR, user)
    motivo = cliente.last_finish_reason
    with _lock:
        _motivos[motivo or "SEM_MOTIVO"] += 1
    caminho.write_text(
        json.dumps({"texto": texto, "finish_reason": motivo}, ensure_ascii=False),
        encoding="utf-8")
    return L.nota_de(texto)


def _pct(certos: int, n: int) -> float:
    return certos / n if n else 0.0


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    todos = bracos()

    pares = sorted({(q, r) for b in todos for q, r in b["respostas"].items()})
    print(f"{len(todos)} bracos publicados, "
          f"{sum(len(b['respostas']) for b in todos)} gradings, "
          f"{len(pares)} pares unicos (pergunta, resposta)")
    print(f"fora da re-correcao (nao guardaram texto de resposta): "
          f"{', '.join(sem_texto()) or 'nenhum'}\n")

    with ThreadPoolExecutor(12) as pool:
        notas = list(pool.map(
            lambda p: _corrigir_novo(str(exemplos[p[0]].query),
                                     str(exemplos[p[0]].gold_answer), p[1]),
            pares))
    depois = dict(zip(pares, notas))

    print(f"finish_reason das chamadas do corretor novo: {dict(_motivos)}")
    if _motivos.get("MAX_TOKENS"):
        print("*** MAX_TOKENS no corretor: a rodada NAO vale, descubra o que cortou")

    # ---- SANIDADE, sem julgamento meu: casos em que a verdade e' inequivoca.
    #
    # A checagem de recusa vem SEPARADA POR TIPO DE PERGUNTA, e essa separacao
    # nao e' cosmetica. A versao original juntava tudo e dizia "recusa tem de
    # ser rejeitada" — mas nas perguntas de abstencao (`_abs`, e as de
    # multi-sessao cujo gabarito comeca com "The information provided is not
    # enough") a recusa e' a RESPOSTA CERTA. Somadas, as duas populacoes se
    # cancelam e a checagem informa o contrario do que aconteceu: no agregado o
    # corretor novo parece ter piorado de 114 para 101, e separado ele vai de
    # 24/39 para 37/39 no unico grupo que se moveu.
    san = {"identica": [0, 0, 0],
           "recusa em pergunta normal": [0, 0, 0],
           "recusa em pergunta de abstencao": [0, 0, 0]}
    for b in todos:
        for qid, resposta in b["respostas"].items():
            gold = str(exemplos[qid].gold_answer).strip().rstrip(".").lower()
            limpa = resposta.strip().rstrip(".").lower()
            abstencao = qid.endswith("_abs") or gold.startswith(
                "the information provided is not enough") or gold.startswith(
                "you did not mention")
            if limpa and limpa == gold:
                alvo, esperado = "identica", True
            elif any(m in limpa for m in RECUSAS):
                alvo = ("recusa em pergunta de abstencao" if abstencao
                        else "recusa em pergunta normal")
                esperado = abstencao
            else:
                continue
            san[alvo][0] += 1
            san[alvo][1] += b["antes"][qid] is esperado
            san[alvo][2] += depois[(qid, resposta)] is esperado
    print(f"\nsanidade (verdade inequivoca)             {'n':>6}{'antes':>8}"
          f"{'depois':>8}")
    for nome, (n, a, d) in san.items():
        print(f"  {nome:<39}{n:>6}{a:>8}{d:>8}")

    # ---- POR CATEGORIA e POR BRACO ----------------------------------------
    por_cat = collections.defaultdict(
        lambda: {"n": 0, "antes": 0, "depois": 0, "sobe": 0, "desce": 0,
                 "abst_antes": 0, "abst_depois": 0, "matcher": 0})
    por_braco = {}

    for b in todos:
        cel = {"n": 0, "antes": 0, "depois": 0, "sobe": 0, "desce": 0,
               "abst_antes": 0, "abst_depois": 0, "matcher": 0,
               "viradas": [], "notas_novas": {},
               "por_categoria": collections.defaultdict(
                   lambda: {"n": 0, "antes": 0, "depois": 0})}
        for qid, resposta in b["respostas"].items():
            a = b["antes"][qid]
            d = depois[(qid, resposta)]
            lex = bool(match(resposta, str(exemplos[qid].gold_answer)))
            cat = exemplos[qid].category
            for alvo in (cel, por_cat[cat]):
                alvo["n"] += 1
                alvo["antes"] += a is True
                alvo["depois"] += d is True
                alvo["sobe"] += a is not True and d is True
                alvo["desce"] += a is True and d is not True
                alvo["abst_antes"] += a is None
                alvo["abst_depois"] += d is None
                alvo["matcher"] += lex
            c = cel["por_categoria"][cat]
            c["n"] += 1
            c["antes"] += a is True
            c["depois"] += d is True
            cel["notas_novas"][qid] = d
            if (a is True) != (d is True):
                cel["viradas"].append({"id": qid, "categoria": cat,
                                       "antes": a, "depois": d})
        cel["por_categoria"] = dict(cel["por_categoria"])
        por_braco[b["braco"]] = cel

    cab = (f"\n{'categoria':<28}{'n':>6}{'antes':>8}{'depois':>8}{'delta':>8}"
           f"{'F->V':>7}{'V->F':>7}{'matcher':>9}")
    print(cab)
    for cat in sorted(por_cat, key=lambda c: -por_cat[c]["n"]):
        v = por_cat[cat]
        a, d = _pct(v["antes"], v["n"]), _pct(v["depois"], v["n"])
        print(f"  {cat:<26}{v['n']:>6}{a:>7.1%}{d:>8.1%}{d - a:>+8.1%}"
              f"{v['sobe']:>7}{v['desce']:>7}{_pct(v['matcher'], v['n']):>9.1%}")
    tn = sum(v["n"] for v in por_cat.values())
    ta = sum(v["antes"] for v in por_cat.values())
    td = sum(v["depois"] for v in por_cat.values())
    ts = sum(v["sobe"] for v in por_cat.values())
    tv = sum(v["desce"] for v in por_cat.values())
    print(f"  {'TOTAL':<26}{tn:>6}{_pct(ta, tn):>7.1%}{_pct(td, tn):>8.1%}"
          f"{_pct(td, tn) - _pct(ta, tn):>+8.1%}{ts:>7}{tv:>7}")
    print(f"\ngradings que mudaram de nota: {ts + tv} de {tn} "
          f"({(ts + tv) / tn:.1%})")

    print(f"\n{'braco':<44}{'n':>5}{'antes':>8}{'depois':>8}{'delta':>8}"
          f"{'F->V':>7}{'V->F':>7}")
    for nome in sorted(por_braco, key=lambda k: -abs(
            _pct(por_braco[k]["depois"], por_braco[k]["n"])
            - _pct(por_braco[k]["antes"], por_braco[k]["n"]))):
        v = por_braco[nome]
        a, d = _pct(v["antes"], v["n"]), _pct(v["depois"], v["n"])
        print(f"  {nome:<42}{v['n']:>5}{a:>7.1%}{d:>8.1%}{d - a:>+8.1%}"
              f"{v['sobe']:>7}{v['desce']:>7}")

    # ---- AS BARRAS, conferidas contra o que foi declarado ANTES ------------
    # Aritmetica, nao julgamento: os quatro numeros estao em
    # previsao_corretor_pergunta.json, commitado antes da primeira chamada.
    def _delta(cat: str) -> float:
        v = por_cat[cat]
        return _pct(v["depois"], v["n"]) - _pct(v["antes"], v["n"])

    pref = por_cat["single-session-preference"]
    multi = por_cat["multi-session"]
    barras = {
        "B1 o interruptor era carga": {
            "barra": "morre se menos de 1% dos 6225 gradings mudarem de nota",
            "medido": f"{ts + tv} de {tn} = {(ts + tv) / tn:.1%}",
            "resultado": "PASSOU" if (ts + tv) / tn >= 0.01 else "FALSIFICADA"},
        "B2 furo da contagem": {
            "barra": "morre se o saldo em multi-session for <= 0",
            "medido": f"{multi['sobe']} F->V, {multi['desce']} V->F, "
                      f"{_delta('multi-session'):+.1%}",
            "resultado": "PASSOU" if multi["sobe"] > multi["desce"] else "FALSIFICADA"},
        "B3 furo da espingarda": {
            "barra": "morre se o saldo em single-session-preference for >= 0",
            "medido": f"{pref['sobe']} F->V, {pref['desce']} V->F, "
                      f"{_delta('single-session-preference'):+.1%}",
            "resultado": "PASSOU" if pref["desce"] > pref["sobe"] else "FALSIFICADA"},
        "B4 a mudanca e' local": {
            "barra": "morre se single-session-user OU -assistant se mover "
                     ">3 pontos em modulo",
            "medido": f"user {_delta('single-session-user'):+.1%}, "
                      f"assistant {_delta('single-session-assistant'):+.1%}",
            "resultado": "PASSOU" if max(
                abs(_delta("single-session-user")),
                abs(_delta("single-session-assistant"))) <= 0.03 else "FALSIFICADA"},
    }
    print("\nas barras, contra o que foi declarado antes:")
    for nome, v in barras.items():
        print(f"  {nome:<32}{v['resultado']:<14}{v['medido']}")

    saida = HERE / "resultados_corretor_pergunta.json"
    saida.write_text(json.dumps({
        "barras": barras,
        "assimetria": {"F->V": ts, "V->F": tv,
                       "leitura": "130 contra 1 e' a assinatura de uma regua "
                                  "mais FROUXA, nao de uma regua re-chaveada. "
                                  "Uma troca de chave conserta nos dois "
                                  "sentidos; esta so' aceita."},
        "gradings": tn,
        "pares_unicos": len(pares),
        "instantaneo": {
            "quando": "2026-08-02",
            "bracos": sorted(por_braco),
            "aviso": "a tabela e' um INSTANTANEO dos bracos publicados no "
                     "momento da rodada. Braco publicado depois nao esta aqui; "
                     "rodar recorrigir.py de novo o inclui e so' paga as "
                     "chamadas dos pares novos."},
        "fora_da_recorrecao": sem_texto(),
        "finish_reason": dict(_motivos),
        "sanidade": {k: {"n": v[0], "antes_ok": v[1], "depois_ok": v[2]}
                     for k, v in san.items()},
        "por_categoria": {k: dict(v) for k, v in por_cat.items()},
        "por_braco": por_braco,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {saida.name}")


if __name__ == "__main__":
    main()
