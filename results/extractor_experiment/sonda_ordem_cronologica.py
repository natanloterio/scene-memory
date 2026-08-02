#!/usr/bin/env python3
"""A ORDEM CRONOLOGICA na rota temporal — de graca, agora que a memoria e' tudo.

O acervo inteiro mudou o que a ordem SIGNIFICA. Enquanto a memoria era top-k, a
ordem do ranqueador selecionava: as k primeiras entravam, o resto ficava fora.
Com o acervo todas entram, e a ordem virou so' apresentacao. E a apresentacao de
hoje e' por parecenca com a pergunta, o que embaralha o tempo — a sessao de marco
pode vir depois da de setembro, numa rota que existe para responder "o que veio
primeiro".

DEZ DAS 19 ERRADAS de temporal dependem de por eventos em linha: 6 de entidade
errada, 1 de ordem trocada, 3 de conta de data.

UMA VARIAVEL: a ordem dos blocos. Tudo o mais identico ao braco do acervo —
prefixo [AAAA/MM/DD], "Today:" no topo, leitor do projeto, raciocinio, teto de
700 mil caracteres.

Previsao registrada e commitada ANTES em `previsao_ordem_cronologica.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_ordem_cronologica.py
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

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402

CHARS_MAX = 700000
TOKENS = 8192
CONTROLE = 118          # o acervo inteiro em ordem de BM25


def memoria_cronologica(exemplo, cru_item):
    """(texto, quantas sessoes ficaram sem data). Acervo inteiro, ordem do tempo.

    Sessao sem data alinhada NAO pode entrar num ponto arbitrario da linha: vai
    para o fim, e quantas foram e' contado e reportado.
    """
    datas = cru_item.get("haystack_dates") or []
    if len(datas) != len(exemplo.units):
        return None
    com_data, sem_data = [], []
    for u in exemplo.units:
        dia = datas[u.ts].split(" (")[0] if u.ts < len(datas) else ""
        (com_data if dia else sem_data).append((dia, u))
    com_data.sort(key=lambda par: par[0])
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    partes = [f"Today: {hoje}"]
    for dia, u in com_data + sem_data:
        partes.append(f"[{dia}]\n{u.text}" if dia else u.text)
    texto = "\n\n".join(partes)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX, len(sem_data)


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"]
    alvos = sorted(q for q, r in pub["rotas"].items() if r == "temporal")

    montadas = {}
    for q in alvos:
        m = memoria_cronologica(exemplos[q], cru[q])
        if m is not None:
            montadas[q] = m
    memorias = {q: m[0] for q, m in montadas.items()}
    cortadas = sum(1 for m in montadas.values() if m[1])
    sem_data = sum(m[2] for m in montadas.values())
    qids = sorted(memorias)
    print(f"rota temporal: {len(alvos)} perguntas, controle (acervo BM25) {CONTROLE}")
    print(f"  {len(qids)} com datas alinhadas, {sem_data} sessoes sem data "
          f"foram para o fim, {cortadas} memorias cortadas")

    cli = S.cliente(TOKENS, True)
    with ThreadPoolExecutor(12) as pool:
        respostas = dict(zip(qids, pool.map(
            lambda q: (L.responder(memorias[q], str(exemplos[q].query), cli,
                                   SYSTEM_PROJETO) or "").strip(), qids)))
    juiz = S.cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                         str(exemplos[q].query),
                                         str(exemplos[q].gold_answer),
                                         respostas[q]), qids)))
    for q in alvos:
        certo.setdefault(q, False)

    acerto = sum(certo.values())
    pal = statistics.mean(len(memorias[q].split()) for q in qids)
    print(f"\n  cronologica  {acerto:>4}/{len(alvos)}  {acerto/len(alvos):>4.0%}"
          f"   {acerto-CONTROLE:+d} vs acervo BM25   {pal:>7.0f} palavras")
    print(f"  previsao 122, faixa 114-127")
    print("  " + ("PAGA" if acerto - CONTROLE >= 3 else "MORRE: nao bate por 3"))

    viram = [q for q in alvos if certo[q] and not base.get(q)]
    caem = [q for q in alvos if not certo[q] and base.get(q)]
    print(f"  viraram para certo: {len(viram)}   quebraram: {len(caem)}")

    n = collections.Counter()
    ca = collections.Counter()
    cd = collections.Counter()
    for q in alvos:
        c = notas[q]["categoria"]
        n[c] += 1
        ca[c] += bool(base.get(q))
        cd[c] += bool(certo[q])
    for c in sorted(n):
        print(f"    {c:<28}{ca[c]:>4} -> {cd[c]:<4} {cd[c]-ca[c]:+d}   de {n[c]}")

    destino = HERE / "resultados_ordem_cronologica.json"
    destino.write_text(json.dumps(
        {"controle": CONTROLE, "acerto": acerto, "n": len(alvos),
         "palavras": round(pal), "cortadas": cortadas, "sessoes_sem_data": sem_data,
         "viraram": viram, "quebraram": caem, "certo": certo,
         "respostas": respostas}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
