#!/usr/bin/env python3
"""O DEV SINTETICO da janela de foco — o cap sem tocar o held-out.

Sondas de consulta-por-data com gabarito POR CONSTRUCAO: a sessao-alvo e'
escolhida por regra deterministica, a pergunta e' plantada ("What did I talk
about in our conversation on <data>?") e a nota e' MECANICA — a sessao com
maior sobreposicao de tokens de conteudo da resposta tem de ser a alvo.
Nenhum gabarito do benchmark e' usado; os 20 haystacks vem de perguntas
temporais FORA das 10 capturadas pelo foco_data.

Regra de decisao (previsao commitada ANTES): cap = a maior fracao testada
cujo acerto focado >= o do acervo cheio nas MESMAS sondas; sem separacao,
sem cap e sem braco v3.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_dev_janela.py
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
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

CAPTURADAS = {"0bc8ad93", "4dfccbf8", "6e984302", "eac54add", "gpt4_1e4a8aec",
              "gpt4_59149c78", "gpt4_68e94288", "gpt4_8279ba03",
              "gpt4_e061b84g", "gpt4_f420262d"}
N_SONDAS = 20
FRACOES = (0.5, 0.7, 0.9)
STOP = set("the a an i my me we our you your it its of to in on at for with and "
           "or was were is are be been did do does have has had that this those "
           "these about from as by not no what which how when where who".split())


def tokens_conteudo(texto: str) -> set[str]:
    return {t for t in re.findall(r"[a-z]{4,}", texto.lower()) if t not in STOP}


def data_de(bruta: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(
            str(bruta).split(" (")[0].strip().replace("/", "-"))
    except ValueError:
        return None


def escolher_alvo(qid: str, exemplo, datas) -> int | None:
    """indice da sessao-alvo: md5(qid) % n, avancando ate' ter turno de
    usuario e data UNICA no acervo."""
    n = len(exemplo.units)
    contagem = {}
    for u in exemplo.units:
        d = data_de(datas[u.ts])
        contagem[d] = contagem.get(d, 0) + 1
    inicio = int(hashlib.md5(qid.encode()).hexdigest(), 16) % n
    for passo in range(n):
        i = (inicio + passo) % n
        u = exemplo.units[i]
        d = data_de(datas[u.ts])
        if d is None or contagem[d] != 1:
            continue
        if "user:" in u.text.lower() and len(tokens_conteudo(u.text)) >= 8:
            return i
    return None


def memoria(exemplo, datas, hoje: str, indices) -> str:
    blocos = [f"Today: {hoje}"]
    for i in indices:
        u = exemplo.units[i]
        blocos.append(f"[{str(datas[u.ts]).split(' (')[0]}]\n{u.text}")
    return "\n\n".join(blocos)


def janela_indices(exemplo, datas, alvo_i: int, fracao: float) -> list[int]:
    """expande dias simetricamente em volta da data-alvo ate' >= fracao."""
    alvo_d = data_de(datas[exemplo.units[alvo_i].ts])
    quer = max(1, round(fracao * len(exemplo.units)))
    for raio in range(0, 400):
        idx = [i for i, u in enumerate(exemplo.units)
               if (d := data_de(datas[u.ts])) is not None
               and abs((d - alvo_d).days) <= raio]
        if len(idx) >= quer:
            return idx
    return list(range(len(exemplo.units)))


def main() -> None:
    exemplos, notas, cru = carregar()
    temporais = sorted(q for q, n in notas.items()
                       if n["categoria"] == "temporal-reasoning"
                       and q not in CAPTURADAS)
    sondas = []
    for q in temporais:
        datas = cru[q].get("haystack_dates") or []
        if len(datas) != len(exemplos[q].units):
            continue
        alvo_i = escolher_alvo(q, exemplos[q], datas)
        if alvo_i is None:
            continue
        sondas.append((q, alvo_i))
        if len(sondas) == N_SONDAS:
            break
    print(f"{len(sondas)} sondas sinteticas montadas")

    cli = S.cliente(8192, True)
    resultados = {}
    for nome_c, fracao in [("cheio", None)] + [(f"f{int(f*100)}", f)
                                               for f in FRACOES]:
        acertos = 0
        for q, alvo_i in sondas:
            datas = cru[q].get("haystack_dates") or []
            hoje = str(cru[q].get("question_date", "")).split(" (")[0]
            alvo_d = str(datas[exemplos[q].units[alvo_i].ts]).split(" (")[0]
            pergunta = (f"What did I talk about in our conversation on "
                        f"{alvo_d}?")
            if fracao is None:
                idx = list(range(len(exemplos[q].units)))
            else:
                idx = janela_indices(exemplos[q], datas, alvo_i, fracao)
            mem = memoria(exemplos[q], datas, hoje, idx)
            resp = (L._chamar(L.CACHE_RESPOSTA, cli, SYSTEM_PROJETO,
                              L.user_leitor(mem, pergunta)) or "").strip()
            toks = tokens_conteudo(resp)
            if not toks:
                continue
            melhor, melhor_n = None, -1
            for i, u in enumerate(exemplos[q].units):
                n_hit = len(toks & tokens_conteudo(u.text))
                if n_hit > melhor_n:
                    melhor, melhor_n = i, n_hit
            acertos += (melhor == alvo_i)
        resultados[nome_c] = acertos
        print(f"  {nome_c:<7} {acertos}/{len(sondas)}")

    cheio = resultados["cheio"]
    cap = None
    for f in sorted(FRACOES, reverse=True):
        if resultados[f"f{int(f*100)}"] >= cheio:
            cap = f
            break
    print(f"\n  regra de decisao: cap = {cap}"
          + ("" if cap else " (SEM separacao — sem braco v3)"))
    (HERE / "resultados_dev_janela.json").write_text(json.dumps(
        {"n_sondas": len(sondas), "sondas": [q for q, _ in sondas],
         "acertos": resultados, "cap": cap},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print("escrito em resultados_dev_janela.json")


if __name__ == "__main__":
    main()
