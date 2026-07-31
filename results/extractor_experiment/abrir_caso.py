#!/usr/bin/env python3
"""Reconstroi a memoria de 600 palavras que o leitor VIU numa pergunta.

Existe porque as duas explicacoes possiveis de um erro com cobertura completa
sao opostas e indistinguiveis de fora:

  a memoria perdeu o ingrediente  -> defeito de escrita, ja atacado hoje;
  a memoria tinha tudo e a resposta errou -> defeito de leitura/raciocinio.

Sem ler a memoria eu escolheria a que confirma o que eu ja acho. Usa exatamente
o mesmo caminho de `benchmark_completo.py` — se divergir, o que se le aqui nao
e' o que o leitor leu.

Uso: .../abrir_caso.py <qid> [<qid> ...]
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402
from aterrar_aparado import aparar  # noqa: E402
from cache_paths import caminho, cliente_de  # noqa: E402
from extract_qwen import Extracted, render  # noqa: E402
from olhar_multissessao import carregar, cobertura  # noqa: E402
from tabela_para_triplas import triplas  # noqa: E402

from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

ORCAMENTO = 600
MODELO = "vertex:gemini-3-flash-preview"


def memoria_de(exemplo, k: int = 5) -> str:
    retriever = make_retriever("bm25")
    cli = cliente_de(MODELO, 32768, False)
    mod = importlib.import_module("extract_uniao")
    diretorio = next(HERE.glob("cache-extract_uniao.*-vertex_gemini-3-flash-preview"))
    por_id = {u.id: u for u in exemplo.units}
    top = [por_id[r.unit_id]
           for r in retriever.retrieve(exemplo.units, exemplo.query, k)]

    fatos: list[Extracted] = []
    for unidade in top:
        arquivo = caminho(diretorio, exemplo.id, unidade, cli, mod.SYSTEM,
                          mod.build_user)
        if not arquivo.exists():
            raise SystemExit(f"sem extracao em cache para {unidade.id}")
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
        fonte = unidade.text[:24000]
        fatos.extend(
            Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
            for f in bruto["facts"])
        for item, motivo in bruto["rejected"]:
            if motivo != "quote not found verbatim in the source":
                continue
            res = aparar(str(item.get("quote", "")), fonte, str(item.get("object", "")))
            if not res:
                continue
            janela, posicao = res
            fatos.append(Extracted(
                speaker="", subject=str(item.get("subject", "")),
                relation=str(item.get("relation", "")),
                object=str(item.get("object", "")), quote=janela,
                start=posicao, end=posicao + len(janela), qualifiers=()))
    linhas = render(fatos).split("\n")
    for unidade in top:
        linhas += [f"{s} {r}: {o}" for s, r, o, _ in triplas(unidade.text[:24000])]
    return C.selecionar(linhas, str(exemplo.query), ORCAMENTO)


def main() -> None:
    exemplos, notas, cru = carregar()
    for qid in sys.argv[1:]:
        e = exemplos[qid]
        n_ouro, n_achado, pos, *_ = cobertura(e, cru[qid])
        print("=" * 78)
        print(f"{qid}   evidencia em {n_ouro} sessoes, top-5 trouxe {n_achado} {pos}")
        print(f"PERGUNTA : {e.query}")
        print(f"GABARITO : {e.gold_answer}")
        print(f"RESPOSTA : {notas[qid]['resposta']}")
        print(f"\n--- MEMORIA QUE O LEITOR VIU ({ORCAMENTO} palavras) ---")
        print(memoria_de(e))
        print()


if __name__ == "__main__":
    main()
