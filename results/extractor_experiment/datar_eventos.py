#!/usr/bin/env python3
"""Resolve as expressoes de tempo dos fatos para a data em que o EVENTO ocorreu.

A sonda anterior (105373a) pregou em cada linha a data da SESSAO — quando aquilo
foi DITO. Deu +33 em temporal e -9 em multi-sessao. A diferenca entre "quando
conversamos" e "quando aconteceu" e a suspeita registrada la, e este script
produz a segunda.

NAO E' RE-EXTRACAO, de proposito. Mandar a data no prompt do extrator mudaria
duas coisas de uma vez — passaria a ter data E passaria a extrair fatos
diferentes — e nenhum ganho se atribuiria. Aqui os fatos sao os mesmos ja
extraidos; muda so o valor do qualifier de tempo.

POR QUE E' BARATO. A resolucao e funcao de (expressao, data da conversa) e nada
mais, entao pares repetidos sao resolvidos uma vez. Medido: 7188 ocorrencias de
[time: ...] nas memorias k=10 das duas categorias fracas, 2313 valores
distintos, 4624 pares distintos — 78 chamadas em lotes de 60.

O QUE ELE NAO RESOLVE, E ISSO E RESPOSTA E NAO FALHA. "recently" (196
ocorrencias), "lately" (93), "soon" nao determinam data; "per day", "daily" sao
frequencia. Esses voltam null e a linha fica como estava. A cobertura da
resolucao e reportada — se ela for baixa, o braco esta medindo pouca coisa e
isso precisa aparecer ANTES do numero de acerto.

GUARDA CONTRA CORTE SILENCIOSO: se o lote nao volta com a mesma quantidade de
itens que entrou, ele e partido ao meio e refeito. Um lote truncado devolveria
menos datas sem erro nenhum, que e o modo de falha que esta bancada ja pagou
quatro vezes.

Uso: /home/loterio/anaconda3/bin/python3 .../datar_eventos.py [--workers=16]
"""
from __future__ import annotations

import collections
import importlib
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
import leitor as L  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_datas import linhas_com_origem  # noqa: E402

from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CACHE = HERE / "cache-datador"
DESTINO = HERE / "datas_de_evento.json"
CATEGORIAS = ("multi-session", "temporal-reasoning")
K, ORCAMENTO, LOTE = 10, 2000, 60

QUAL_TEMPO = re.compile(r"\[time: ([^\]]+)\]")
# AAAA sozinho TAMBEM e' resposta. A primeira versao exigia mes, e o modelo
# devolvia "1902" para "1902" — 409 pares viraram null calado por causa do meu
# validador, nao do modelo. Verificado no cache antes de mexer.
FORMATO = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")

SYSTEM = (
    "You resolve time expressions to the date the EVENT happened. Return ONLY a "
    'JSON array, one object per input item: {"i": int, "date": str|null}.\n'
    "\n"
    "Each input item has `expr` (the expression) and `said_on` (the date the "
    "sentence was spoken, YYYY-MM-DD).\n"
    "\n"
    "Rules:\n"
    "- `date` is YYYY-MM-DD when the expression fixes a day, YYYY-MM when it "
    "only fixes a month, and null otherwise.\n"
    "- Offsets resolve against `said_on`: 'yesterday' is the day before, 'last "
    "week' is seven days before, 'last month' is the month before (YYYY-MM), "
    "'three weeks ago' is twenty-one days before.\n"
    "- An expression that is already absolute resolves to itself. When it has "
    "no year ('March 12th', 'last Tuesday'), pick the most recent such date at "
    "or before `said_on`.\n"
    "- null when the expression gives NO offset and NO date: 'recently', "
    "'lately', 'soon', 'currently', 'in the future', 'a while back'.\n"
    "- null for frequency and duration, which are not event dates: 'daily', "
    "'per day', 'per year', 'for 20 minutes', 'every morning'.\n"
    "- Do not guess. null is the right answer whenever the expression does not "
    "determine when it happened."
)


def _cliente(max_tokens: int = 8192):
    cli = set_token_budget(make_client(MODELO), max_tokens)
    cli.think = False
    return cli


def _pedir(itens: list[dict], cli) -> dict[int, str | None]:
    """{i: data} para um lote. Parte o lote ao meio se a contagem nao bater."""
    user = json.dumps([{"i": it["i"], "expr": it["expr"], "said_on": it["said_on"]}
                       for it in itens], ensure_ascii=False) + "\n\nJSON:"
    bruto = L._chamar(CACHE, cli, SYSTEM, user)
    saida: dict[int, str | None] = {}
    try:
        inicio, fim = bruto.find("["), bruto.rfind("]")
        for obj in json.loads(bruto[inicio:fim + 1]):
            data = obj.get("date")
            if data is not None:
                data = str(data).strip()
                if not FORMATO.match(data):     # formato invalido nao entra
                    data = None
            saida[int(obj["i"])] = data
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        saida = {}
    if len(saida) != len(itens):
        if len(itens) == 1:
            return {itens[0]["i"]: None}        # desiste deste, nao do lote
        meio = len(itens) // 2
        return {**_pedir(itens[:meio], cli), **_pedir(itens[meio:], cli)}
    return saida


def main() -> None:
    trabalhadores = int(next((a.split("=", 1)[1] for a in sys.argv[1:]
                              if a.startswith("--workers=")), "16"))
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))

    alvos = [q for q, n in notas.items() if n["categoria"] in CATEGORIAS]
    ocorrencias = collections.Counter()
    pares: dict[tuple[str, str], None] = {}
    for qid in alvos:
        ps = linhas_com_origem(exemplos[qid], K, cli_ex, mod, diretorio)
        if ps is None:
            continue
        linhas = [linha for _, linha in ps]
        datas = cru[qid].get("haystack_dates") or []
        for i in C.selecionar_idx(linhas, str(exemplos[qid].query), ORCAMENTO):
            unidade = ps[i][0]
            if unidade.ts >= len(datas):
                continue
            dia = datas[unidade.ts].split(" (")[0].replace("/", "-")
            for valor in QUAL_TEMPO.findall(linhas[i]):
                chave = (valor.strip().lower(), dia)
                pares.setdefault(chave, None)
                ocorrencias[chave] += 1

    itens = [{"i": n, "expr": e, "said_on": d}
             for n, (e, d) in enumerate(sorted(pares))]
    print(f"{sum(ocorrencias.values())} ocorrencias de [time: ...] em "
          f"{len(alvos)} perguntas")
    print(f"{len(itens)} pares distintos (expressao, data da conversa) a resolver")
    lotes = [itens[i:i + LOTE] for i in range(0, len(itens), LOTE)]
    print(f"{len(lotes)} chamadas em lotes de {LOTE}", flush=True)

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = _cliente()
        return local.c

    with ThreadPoolExecutor(trabalhadores) as pool:
        partes = list(pool.map(lambda lote: _pedir(lote, _cli()), lotes))
    resolvido: dict[int, str | None] = {}
    for parte in partes:
        resolvido.update(parte)

    saida = {}
    resolvidas = ocor_resolvidas = 0
    for item in itens:
        data = resolvido.get(item["i"])
        chave = (item["expr"], item["said_on"])
        if data:
            resolvidas += 1
            ocor_resolvidas += ocorrencias[chave]
        saida[f"{item['expr']}|{item['said_on']}"] = data

    print(f"\nCOBERTURA — e' o numero que decide se o braco mede alguma coisa:")
    print(f"  pares resolvidos:      {resolvidas}/{len(itens)} = "
          f"{resolvidas/max(len(itens),1):.0%}")
    print(f"  ocorrencias cobertas:  {ocor_resolvidas}/{sum(ocorrencias.values())} = "
          f"{ocor_resolvidas/max(sum(ocorrencias.values()),1):.0%}")

    mais = collections.Counter()
    for item in itens:
        mais[(item["expr"], bool(resolvido.get(item["i"])))] += ocorrencias[
            (item["expr"], item["said_on"])]
    print("\n  amostra — expressao, resolveu?, ocorrencias:")
    for (expr, ok), n in mais.most_common(16):
        print(f"    {n:>5}  {'SIM' if ok else 'nao':<4} {expr[:60]}")

    DESTINO.write_text(json.dumps(saida, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    print(f"\nescrito em {DESTINO.name}")


if __name__ == "__main__":
    main()
