#!/usr/bin/env python3
"""A LICENCA DE ABSTENCAO sobre o ACERVO — a setima tentativa, e a primeira em
que a instrucao e' verificavel.

Depois do acervo, das 15 perguntas que faltam para superar a Mastra fora de KU,
ONZE sao de abstencao. O eixo que resistiu a seis mecanismos virou o gargalo
aritmetico da meta.

O QUE MUDOU NAO E' A REDACAO. A licenca diz "If the facts above do not contain
what the question asks for". Enquanto a memoria era top-5 ou top-20, essa
instrucao pedia ao modelo uma afirmacao que ele NAO PODIA VERIFICAR — ausencia
do trecho recuperado nao e' ausencia do acervo. Agora a memoria E' o acervo
inteiro e a mesma frase virou uma pergunta respondivel. As seis mortes
anteriores, inclusive a licenca v3, foram todas na condicao antiga.

UMA VARIAVEL por celula: a licenca no leitor das rotas temporal e tronco. A
contagem ja' tem licenca e fica de fora.

Previsao registrada e commitada ANTES em `previsao_licenca_acervo.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_licenca_acervo.py
"""
from __future__ import annotations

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
from sonda_acervo_rotas import memoria_acervo  # noqa: E402
from sonda_k_temporal import memoria_k  # noqa: E402
from sonda_licenca_v3 import LICENCA_V3  # noqa: E402

TOKENS = 8192
CONTROLE = {"temporal": 118, "tronco": 122}


def main() -> None:
    exemplos, notas, cru = carregar()
    pub = json.loads((HERE / "resultados_sistema.json").read_text(encoding="utf-8"))
    base = {}
    base.update(json.loads((HERE / "resultados_k_temporal.json").read_text(
        encoding="utf-8"))["k0"]["certo"])
    for rota, dados in json.loads((HERE / "resultados_acervo_rotas.json").read_text(
            encoding="utf-8")).items():
        base.update(dados["certo"])

    denso = S.Denso()
    juiz = S.cliente(256, False)
    saida = {}
    for rota in ("temporal", "tronco"):
        alvos = sorted(q for q, r in pub["rotas"].items() if r == rota)
        system, _, pensar = S.LEITOR[rota]
        cli = S.cliente(TOKENS, pensar)

        memorias = {}
        for q in alvos:
            if rota == "temporal":
                m = memoria_k(exemplos[q], cru[q], 0)
                if m is not None:
                    memorias[q] = m[0]
            else:
                memorias[q] = memoria_acervo(rota, exemplos[q], denso)[0]
        qids = sorted(memorias)

        with ThreadPoolExecutor(12) as pool:
            respostas = dict(zip(qids, pool.map(
                lambda q: (L._chamar(L.CACHE_RESPOSTA, cli, system + LICENCA_V3,
                                     L.user_leitor(memorias[q],
                                                   str(exemplos[q].query)))
                           or "").strip(), qids)))
        with ThreadPoolExecutor(12) as pool:
            certo = dict(zip(qids, pool.map(
                lambda q: S.corrigir_oficial(juiz, notas[q]["categoria"], q,
                                             str(exemplos[q].query),
                                             str(exemplos[q].gold_answer),
                                             respostas[q]), qids)))
        for q in alvos:
            certo.setdefault(q, False)

        ab = [q for q in alvos if q.endswith("_abs")]
        no = [q for q in alvos if not q.endswith("_abs")]
        a_ab, d_ab = sum(bool(base[q]) for q in ab), sum(bool(certo[q]) for q in ab)
        a_no, d_no = sum(bool(base[q]) for q in no), sum(bool(certo[q]) for q in no)
        total, ctrl = d_ab + d_no, CONTROLE[rota]
        print(f"\n{rota}: {len(alvos)} perguntas, controle (acervo) {ctrl}")
        print(f"  {'abstencao':<12}{a_ab:>4} -> {d_ab:<4} {d_ab-a_ab:+d}   de {len(ab)}")
        print(f"  {'as outras':<12}{a_no:>4} -> {d_no:<4} {d_no-a_no:+d}   de {len(no)}")
        print(f"  {'TOTAL':<12}{ctrl:>4} -> {total:<4} {total-ctrl:+d}")
        print("  " + ("PAGA" if total > ctrl else "MORRE: o total da rota nao subiu"))
        saida[rota] = {"controle": ctrl, "total": total, "n": len(alvos),
                       "abstencao": [a_ab, d_ab, len(ab)],
                       "outras": [a_no, d_no, len(no)],
                       "certo": certo, "respostas": respostas}

    destino = HERE / "resultados_licenca_acervo.json"
    anterior = (json.loads(destino.read_text(encoding="utf-8"))
                if destino.exists() else {})
    destino.write_text(json.dumps({**anterior, **saida}, indent=2,
                                  ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
