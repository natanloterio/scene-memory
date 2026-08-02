#!/usr/bin/env python3
"""O TETO DE ORACULO sob o corretor OFICIAL do LongMemEval.

POR QUE ISTO EXISTE. Os tetos publicados deste repositorio foram corrigidos pelo
CORRETOR V2 — confundimento descoberto e registrado no proprio veredito
(resultados_teto_quatro_veredito.json). Os alvos da Mastra estao no criterio
OFICIAL. Comparar alvo oficial contra teto V2 e' regua diferente nos dois lados,
que e' o defeito que esta bancada mais paga para nao cometer.

E o defeito nao e' academico: sob o teto V2, tres dos seis alvos da meta sao
inalcancaveis POR CONSTRUCAO (temporal 128 > 124, user 68 > 65, preference
30 > 17). Se esses tetos forem artefato da regua, tres "impossiveis" viram
alcancaveis sem uma unica chamada de leitor.

ZERO CHAMADA DE LEITOR. As respostas do oraculo ja' estao gravadas:
  - resultados_teto_quatro.json   temporal(133) user(70) assistant(56) pref(30)
  - resultados_teto_contagem.json multi-session(113)
So' o juiz custa: ~600 chamadas curtas, com cache.

A CONFIGURACAO DO JUIZ FOI RECUPERADA POR IMPRESSAO DIGITAL, nao suposta.
Trinta combinacoes de (tokens, think, split system/user) testadas contra
cache-corretor; so' `system="" / user=prompt / 256 tokens / think=False` tem
gradings ja' pagos la'. E' a mesma que produziu resultados_corretor_oficial.json,
entao teto e sistema ficam na mesma regua.

Uso: /home/loterio/anaconda3/bin/python3 .../teto_oficial.py
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402

from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
TOKENS = 256          # recuperado por impressao digital, nao escolhido
FRACAO_AMBIGUA_MAX = 0.02

# O sistema de hoje, na regua OFICIAL, declarado ANTES na previsao. A barra de
# validade e' teto >= isto.
HOJE_OFICIAL = {
    "temporal-reasoning": 114,
    "single-session-user": 64,
    "single-session-assistant": 56,
    "single-session-preference": 26,      # com o prompt v2 de recomendacao
    "multi-session": 115,                 # nas 133; a sonda de teto cobre 113
}
TETO_V2 = {
    "temporal-reasoning": 124, "single-session-user": 65,
    "single-session-assistant": 55, "single-session-preference": 17,
    "multi-session": 93,
}
# Superar a Mastra com gpt-5-mini, em perguntas.
ALVO = {
    "temporal-reasoning": 128, "single-session-user": 68,
    "single-session-assistant": 53, "single-session-preference": 30,
    "multi-session": 117,
}

FONTES = (
    ("resultados_teto_quatro.json", None, ("cru", "cru_pensando")),
    ("resultados_teto_contagem.json", "multi-session",
     ("texto_cru", "texto_cru_pensando")),
)


def cliente():
    cli = set_token_budget(make_client(MODELO), TOKENS)
    cli.think = False
    return cli


def _cache_oficial(cli, prompt: str) -> str:
    """O oficial manda o prompt inteiro como USER, com system vazio."""
    return L._chamar(L.CACHE_NOTA, cli, "", prompt)


def corrigir_oficial(cli, categoria: str, qid: str, pergunta: str, gold: str,
                     resposta: str) -> tuple[bool, bool]:
    """(nota, ambigua). Abstencao pelo sufixo _abs, como no benchmark deles."""
    prompt = CO.prompt_oficial(categoria, pergunta, gold, resposta,
                               abstention=qid.endswith("_abs"))
    bruto = str(_cache_oficial(cli, prompt)).strip().lower()
    ambigua = not (bruto.startswith("yes") or bruto.startswith("no"))
    return CO.nota_oficial(bruto), ambigua


def carregar_bracos(exemplos, notas) -> dict:
    """{categoria: {braco: {qid: resposta}}} a partir dos arquivos gravados."""
    fora = {}
    for arquivo, categoria_fixa, nomes in FONTES:
        dados = json.loads((HERE / arquivo).read_text(encoding="utf-8"))
        alvos = ([(categoria_fixa, dados)] if categoria_fixa
                 else list(dados.items()))
        for categoria, no in alvos:
            for nome in nomes:
                respostas = no[nome]["respostas"]
                for qid in respostas:
                    if qid not in notas:
                        raise KeyError(
                            f"{qid} nao esta em resultados_benchmark_completo."
                            " Sem categoria nao ha' template oficial, e"
                            " escolher um padrao aqui e' o defeito que o raise"
                            " do proprio codigo deles pegou em KU.")
                fora.setdefault(categoria, {})[nome] = respostas
    return fora


def main() -> None:
    exemplos, notas, _ = carregar()
    cli = cliente()
    bracos = carregar_bracos(exemplos, notas)

    saida, ambiguas_total, chamadas = {}, 0, 0
    for categoria in ("temporal-reasoning", "single-session-user",
                      "single-session-assistant", "single-session-preference",
                      "multi-session"):
        por_braco = bracos[categoria]
        nome_teto = list(por_braco)[-1]        # o braco com raciocinio
        qids = sorted(por_braco[nome_teto])
        n = len(qids)
        print(f"\n{categoria}: {n} perguntas")

        resultado = {}
        for nome, respostas in por_braco.items():
            with ThreadPoolExecutor(12) as pool:
                notas_braco = list(pool.map(
                    lambda q: corrigir_oficial(
                        cli, notas[q]["categoria"], q, str(exemplos[q].query),
                        str(exemplos[q].gold_answer), respostas[q]),
                    qids))
            chamadas += len(qids)
            certo = {q: bool(v[0]) for q, v in zip(qids, notas_braco)}
            ambiguas = sum(1 for v in notas_braco if v[1])
            ambiguas_total += ambiguas
            resultado[nome] = {"certo": certo, "acerto": sum(certo.values()),
                               "ambiguas": ambiguas}
            print(f"  {nome:<18}{sum(certo.values()):>4}/{n}"
                  f" = {sum(certo.values())/n:>4.0%}"
                  f"   ambiguas {ambiguas}")

        teto = resultado[nome_teto]["acerto"]
        hoje, v2, alvo = (HOJE_OFICIAL[categoria], TETO_V2[categoria],
                          ALVO[categoria])
        print(f"  {'TETO oficial':<18}{teto:>4}/{n}"
              f"    (V2 dizia {v2}, delta {teto - v2:+d})")
        print(f"  {'hoje (oficial)':<18}{hoje:>4}      folga ate' o teto "
              f"{teto - hoje:+d}")
        print(f"  {'alvo Mastra':<18}{alvo:>4}      "
              f"{'ALCANCAVEL' if teto >= alvo else 'ACIMA DO TETO'}"
              f" ({teto - alvo:+d})")
        if categoria != "multi-session" and teto < hoje:
            print("  BARRA DE VALIDADE ROMPIDA: teto abaixo do sistema de hoje")

        erradas = [q for q in qids if not resultado[nome_teto]["certo"][q]]
        saida[categoria] = {
            "n": n, "hoje_oficial": hoje, "teto_v2": v2, "teto_oficial": teto,
            "alvo_mastra": alvo, "alcancavel": teto >= alvo,
            "erradas_no_teto": erradas, **resultado,
        }

    fracao = ambiguas_total / max(chamadas, 1)
    print(f"\nguarda de parse: {ambiguas_total}/{chamadas} = {fracao:.2%}"
          f"{'  ACIMA DA BARRA DE 2%' if fracao > FRACAO_AMBIGUA_MAX else ''}")
    saida["_guarda_parse"] = {"ambiguas": ambiguas_total, "chamadas": chamadas,
                              "fracao": fracao}

    destino = HERE / "resultados_teto_oficial.json"
    destino.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"escrito em {destino.name}")


if __name__ == "__main__":
    main()
