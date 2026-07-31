#!/usr/bin/env python3
"""Quanto do espaco de memoria deve ir para fatos, e quanto para o texto original?

A configuracao que venceu ate agora divide o espaco meio a meio entre os dois.
Metade foi o PRIMEIRO valor que testei, nao uma escolha — este script varre as
proporcoes para saber se existe melhor.

Tambem responde uma pergunta que ficou mal medida: os tres modelos extratores
empataram quando comparados SOZINHOS. Nada garante que empatem como a metade
"fato" de uma memoria mista, porque ali o que conta e' trazer o que o texto
original NAO traz, e nao cobrir tudo sozinho.

Nenhuma chamada de modelo: tudo sai das extracoes ja gravadas.

Uso:
  P=/home/loterio/anaconda3/bin/python3
  $P results/extractor_experiment/varredura_cota.py          # top-5
  $P results/extractor_experiment/varredura_cota.py --k=0    # todas as sessoes
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import curva_orcamento as C  # noqa: E402  reusa selecao BM25 e leitura do cache
from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import wants_assistant_facts  # noqa: E402

FRACOES = (0.0, 0.25, 0.4, 0.5, 0.6, 0.75, 1.0)
ORCAMENTOS = (300, 600, 1200)


def montar(fontes: list[str], fatos: list[str], consulta: str,
           orcamento: int, fracao: float) -> str:
    """A memoria: `fracao` do espaco em fatos, o resto em texto original.

    Os dois pools sao selecionados SEPARADAMENTE. Junta-los num so' faz a busca
    por relevancia ignorar os fatos — medido: ela gasta de 1% a 10% do espaco
    neles, porque um fato tem tres palavras e uma linha de conversa tem trinta.
    """
    espaco_fato = int(orcamento * fracao)
    espaco_texto = orcamento - espaco_fato
    partes = []
    if espaco_texto > 0:
        partes.append(C.selecionar(fontes, consulta, espaco_texto))
    if espaco_fato > 0:
        partes.append(C.selecionar(fatos, consulta, espaco_fato))
    return "\n".join(p for p in partes if p)


def main() -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    alvo = set(json.loads((HERE / "prediction.json").read_text(
        encoding="utf-8"))["baseline_12_alvo"]["ids_que_perdem"])
    ids = sorted(i for i, e in exemplos.items()
                 if e.category == "single-session-assistant"
                 and wants_assistant_facts(e.query) and i not in alvo)
    retriever = make_retriever("bm25")
    tops = {}
    for qid in ids:
        e = exemplos[qid]
        if C.K <= 0:
            tops[qid] = list(e.units)
        else:
            por_id = {u.id: u for u in e.units}
            tops[qid] = [por_id[r.unit_id]
                         for r in retriever.retrieve(e.units, e.query, C.K)]
    fontes = {qid: [linha for u in tops[qid] for linha in u.text[:24000].split("\n")]
              for qid in ids}

    modelos = [("gemini-3-flash", "vertex_gemini-3-flash-preview"),
               ("gemini-2.5-pro", "vertex_gemini-2.5-pro"),
               ("gemini-2.5-flash", "vertex_gemini-2.5-flash")]
    escopo = "todas as sessoes" if C.K <= 0 else f"as {C.K} melhores sessoes"
    print(f"\nRespostas preservadas de {len(ids)}, com {escopo} disponiveis.")
    print("Cada coluna e' quanto do espaco foi reservado para FATOS; o resto e'")
    print("texto original. 0% = so' texto, 100% = so' fatos.\n")

    for rotulo, arm in modelos:
        fatos = C.cenas_prompt_novo(arm, ids, tops)
        if len(fatos) != len(ids):
            print(f"  {rotulo}: extracao incompleta ({len(fatos)}/{len(ids)}), pulando")
            continue
        print(f"  extrator: {rotulo}")
        print(f"    {'espaco':<10}" + "".join(f"{int(f*100):>6}%" for f in FRACOES))
        for orcamento in ORCAMENTOS:
            celulas = []
            for fracao in FRACOES:
                acertos = sum(
                    match(montar(fontes[q], fatos[q], str(exemplos[q].query),
                                 orcamento, fracao), str(exemplos[q].gold_answer))
                    for q in ids)
                celulas.append(f"{acertos:>7}")
            melhor = max(range(len(FRACOES)),
                         key=lambda i: int(celulas[i]))
            celulas[melhor] = celulas[melhor].strip().rjust(6) + "*"
            print(f"    {orcamento:>4} palavras" + "".join(celulas))
        print()
    print("  * melhor proporcao naquela linha")


if __name__ == "__main__":
    main()
