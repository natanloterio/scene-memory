#!/usr/bin/env python3
"""De ONDE vem o '61% dos erros de contagem sao para baixo'?

A guarda de reproducao de `sonda_sublistagem.py` falhou: na celula campea o
numero deu 39%, nao 61%. A previsao dizia o que fazer nesse caso — PARAR e
reportar que a celula auditada nao e' a que gerou o 61%. Isto e' a segunda
metade daquela guarda: varre as celulas de contagem JA' PUBLICADAS e recalcula
a fracao de erros para baixo em cada uma, das duas maneiras que a bancada ja'
usou:

  numerico   todo par (resposta, gabarito) com numero dos dois lados, errado
             quando os numeros diferem
  corrigido  so' as que o CORRETOR reprovou (e' o que `sonda_enumerar.py` e
             `sonda_oraculo_contagem.py` fizeram: `if certo: continue`)

Zero chamada nova: le' respostas ja' gravadas em disco.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_sublistagem_guarda.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from sonda_sublistagem import numero, numero_gabarito  # noqa: E402

from scene_memory import datasets  # noqa: E402

CELULAS = [
    ("resultados_texto_recuperado.json", ["top3", "top5"]),
    ("resultados_texto_recuperado_10.json", ["top10"]),
    ("resultados_texto_recuperado_20_999.json", ["top20", "top999"]),
    ("resultados_citacao_enumerar.json", None),
    ("resultados_teto_contagem.json", None),
    ("resultados_oraculo_contagem.json", None),
    ("resultados_classe.json", None),
    ("resultados_varrer_contar.json", None),
    ("resultados_enumerar_v2.json", ["base1024", "enumerar"]),
    ("resultados_enumerar.json", ["base1024", "enumerar"]),
    ("resultados_uniao_sorteios.json", None),
]


def celulas_de(objeto):
    """Todo dicionario que tenha 'respostas' e alguma nota."""
    for chave, valor in objeto.items():
        if isinstance(valor, dict) and "respostas" in valor:
            yield chave, valor
        elif isinstance(valor, dict):
            for sub, v in valor.items():
                if isinstance(v, dict) and "respostas" in v:
                    yield f"{chave}|{sub}", v


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    print(f"{'arquivo':<44}{'celula':<24}{'n':>4}{'num':>16}{'corrigido':>18}")
    for arquivo, filtro in CELULAS:
        caminho = HERE / arquivo
        if not caminho.exists():
            continue
        objeto = json.loads(caminho.read_text(encoding="utf-8"))
        for nome, cel in celulas_de(objeto):
            if filtro and nome.split("|")[0] not in filtro and nome not in filtro:
                continue
            resp = cel["respostas"]
            certo = cel.get("certo") or cel.get("nota_v1") or {}
            ab = ac = 0
            abc = acc = 0
            for q, r in resp.items():
                if q not in exemplos:
                    continue
                a = numero(r)
                g = numero_gabarito(str(exemplos[q].gold_answer))
                if a is None or g is None or a == g:
                    continue
                ab += a < g
                ac += a > g
                if not certo.get(q, False):
                    abc += a < g
                    acc += a > g
            n, nc = ab + ac, abc + acc
            print(f"{arquivo:<44}{nome:<24}{len(resp):>4}"
                  f"{f'{ab}/{n} = {ab/max(n,1):.0%}':>16}"
                  f"{f'{abc}/{nc} = {abc/max(nc,1):.0%}':>18}")


if __name__ == "__main__":
    main()
