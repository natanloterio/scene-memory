#!/usr/bin/env python3
"""Ligar o `scene_memory/facts/` no caminho de leitura — o que ele ja' entrega.

O modulo tem ~2.500 linhas com testes e o hand-off registra que NADA o consome
alem dos proprios testes. Antes de desenhar grafo novo, medir o que existe.

O QUE ELE MUDA, DEPOIS DE LER O CODIGO:

1. O ranqueador pontua contra a FRASE DE ORIGEM do fato, nao contra a tripla
   renderizada (`facts/render.py:_document`). O seletor de hoje ranqueia a
   tripla nua, que "compartilha quase nenhum vocabulario com uma pergunta em
   linguagem natural". Isso decide quais linhas sobrevivem ao corte.
2. O orcamento e' contado no candidato JUNTADO, nao como soma de custos por
   linha — o proprio docstring conta que a versao somada estoura o orcamento em
   silencio.
3. Supersessao por relacao, com CUMULATIVE no padrao. Para contagem isso e' o
   certo e nao muda nada hoje: nenhuma relacao esta' registrada como FUNCTIONAL.

O QUE ELE NAO MUDA, E E' O PONTO: `render_budgeted` recebe uma sequencia PLANA
de statements e emite uma linha por statement. O `project()`, que agrupa por
(sujeito, relacao) e separa vivo de superseded, NAO e' chamado pelo
renderizador. O agrupamento existe e nao chega ao prompt.

Este braco mede (1) e (2) — que e' o que "ligar o que existe" quer dizer hoje —
com O MESMO CONJUNTO DE FATOS do controle. Uma variavel: como as linhas sao
escolhidas para caber no orcamento.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_factstore.py [categoria]
"""
from __future__ import annotations

import importlib
import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted  # noqa: E402
from leitor import cliente_leitor, corrigir, responder  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.facts.registry import RelationRegistry  # noqa: E402
from scene_memory.facts.render import render_budgeted  # noqa: E402
from scene_memory.facts.projection import project  # noqa: E402
from scene_memory.facts.types import Qualifier, Statement, TextSpan  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
K, ORCAMENTO = 10, 2000


def _quando(datas, unidade) -> datetime:
    """A data da sessao. E' o campo que o docstring de facts/types.py diz que
    `datasets/lme.py` errou em 133 das 422 — aqui ele entra certo."""
    if unidade.ts < len(datas):
        dia = datas[unidade.ts].split(" (")[0]
        try:
            return datetime.strptime(dia, "%Y/%m/%d").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.fromtimestamp(unidade.ts, tz=timezone.utc)


def statements_de(exemplo, k, cli, mod, diretorio, datas):
    """Os MESMOS fatos do controle, como Statement do fact store."""
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in make_retriever("bm25").retrieve(exemplo.units, exemplo.query, k)]
    saida: list[Statement] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM, mod.build_user)
        if not arquivo.exists():
            return None
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        quando = _quando(datas, unidade)
        crus = [Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                for f in bruto["facts"]]
        for item, motivo in bruto["rejected"]:
            if motivo != "quote not found verbatim in the source":
                continue
            res = aparar(str(item.get("quote", "")), fonte, str(item.get("object", "")))
            if not res:
                continue
            janela, posicao = res
            crus.append(Extracted(
                speaker="", subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")),
                object=str(item.get("object", "")), quote=janela,
                start=posicao, end=posicao + len(janela), qualifiers=()))
        for f in crus:
            saida.append(Statement(
                subject=f.subject, relation=f.relation, object=f.object,
                speaker=f.speaker or "user", observed_at=quando,
                provenance=TextSpan(source_id=unidade.id, start=f.start,
                                    end=f.end, text=f.quote),
                qualifiers=tuple(Qualifier(kind=k_, value=v) for k_, v in f.qualifiers),
                extractor="uniao"))
        # as celulas de tabela entram como no controle; a citacao delas e' a
        # propria linha, que e' o que existe de origem para elas
        for s, r, o, _ in triplas(unidade.text[:24000]):
            linha = f"{s} {r}: {o}"
            saida.append(Statement(
                subject=s, relation=r, object=o, speaker="user",
                observed_at=quando,
                provenance=TextSpan(source_id=unidade.id, start=0,
                                    end=len(linha), text=linha),
                extractor="tabela"))
    return saida


def main() -> None:
    categoria = sys.argv[1] if len(sys.argv) > 1 else CATEGORIA
    exemplos, notas, cru = carregar()
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    registry = RelationRegistry()
    alvos = [q for q, n in notas.items() if n["categoria"] == categoria]

    memorias, grupos_por_pergunta, descartadas = {}, [], []
    for qid in alvos:
        datas = cru[qid].get("haystack_dates") or []
        sts = statements_de(exemplos[qid], K, cli, mod, diretorio, datas)
        if sts is None:
            continue
        texto, mantidas, fora, _ = render_budgeted(sts, str(exemplos[qid].query), ORCAMENTO)
        memorias[qid] = texto
        descartadas.append(fora)
        grupos = project(sts, registry)
        grupos_por_pergunta.append(len(grupos))
    qids = sorted(memorias)

    print(f"{categoria}: {len(qids)} perguntas, k={K}, orcamento={ORCAMENTO}\n")
    print(f"  statements por pergunta que NAO couberam: "
          f"{statistics.mean(descartadas):.0f}")
    print(f"  grupos (sujeito, relacao) por pergunta: "
          f"{statistics.mean(grupos_por_pergunta):.0f}   "
          f"— calculados e NAO usados pelo renderizador")

    local = threading.local()

    def _cli():
        if not hasattr(local, "c"):
            local.c = cliente_leitor()
        return local.c

    with ThreadPoolExecutor(16) as pool:
        respostas = list(pool.map(
            lambda q: responder(memorias[q], str(exemplos[q].query), _cli()), qids))
    with ThreadPoolExecutor(16) as pool:
        avaliadas = list(pool.map(
            lambda t: corrigir(str(exemplos[t[0]].query),
                               str(exemplos[t[0]].gold_answer), t[1], _cli()),
            list(zip(qids, respostas))))

    certo = {q: (a is True) for q, a in zip(qids, avaliadas)}
    resp = dict(zip(qids, respostas))
    controle = json.loads((HERE / "resultados_varredura_k.json").read_text(
        encoding="utf-8"))[f"{categoria}|k={K}|{ORCAMENTO}"]["por_pergunta"]

    c = sum(controle[q] for q in qids)
    f = sum(certo[q] for q in qids)
    print(f"\n  controle (seletor de hoje)   {c:>3}/{len(qids)} = {c/len(qids):>4.0%}")
    print(f"  fact store (ranqueia a fonte) {f:>3}/{len(qids)} = {f/len(qids):>4.0%}"
          f"   {f - c:+d}")
    print(f"\n  palavras por memoria: "
          f"{statistics.mean(len(memorias[q].split()) for q in qids):.0f}")
    print(f"\n  ganhou {sum(1 for q in qids if certo[q] and not controle[q])}, "
          f"perdeu {sum(1 for q in qids if not certo[q] and controle[q])}")

    destino = HERE / f"resultados_factstore_{categoria}.json"
    destino.write_text(json.dumps(
        {"categoria": categoria, "n": len(qids), "controle": c, "factstore": f,
         "por_pergunta": certo, "respostas": resp,
         "matcher": sum(match(resp[q], str(exemplos[q].gold_answer))
                        for q in qids) / len(qids)},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
