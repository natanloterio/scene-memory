#!/usr/bin/env python3
"""Re-aterra os fatos REJEITADOS ignorando markdown, e mede o que muda.

Achado que motiva isto: de 38% a 74% de todas as rejeicoes, em TODOS os arms,
sao citacoes que diferem da fonte apenas por `**`. O modelo copia
    Gochujang (Korean chili paste): This fermented...
de uma fonte que tem
    **Gochujang** (Korean chili paste): This fermented...
O str.find falha, o fato e' DESTRUIDO, e a taxa de rejeicao — que o relatorio
trata como medida de alucinacao — conta isso como se o modelo tivesse inventado.

Este script nao chama modelo nenhum: o cache ja guarda os itens rejeitados com o
motivo, entao a re-analise sai de graca e cobre os arms ja publicados.

O que ele NAO faz: mudar o matcher, o gold, o retriever ou o k. A comparacao
continua valendo. A unica coisa que muda e' a regra de grounding na ESCRITA, que
e' onde o defeito esta.

Uso: /home/loterio/anaconda3/bin/python3 results/extractor_experiment/replay_markdown.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from extract_qwen import Extracted, render  # noqa: E402
from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402

UNIT_CHARS = 24000
# So' os marcadores de enfase. NAO normalizamos espaco, pontuacao nem caixa: cada
# relaxamento a mais aumenta a chance de casar num ponto errado da fonte, e o
# ponto do grounding e' justamente ser dificil de satisfazer por acidente.
_MARCADORES = re.compile(r"[*_`]")


def sem_marcadores(texto: str) -> str:
    return _MARCADORES.sub("", texto)


def carregar_fontes(ids: list[str]) -> dict[tuple[str, str], str]:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    retriever = make_retriever("bm25")
    fontes = {}
    for qid in ids:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        for hit in retriever.retrieve(exemplo.units, exemplo.query, 5):
            fontes[(qid, hit.unit_id)] = por_id[hit.unit_id].text[:UNIT_CHARS]
    return fontes, exemplos


def reaterrar(item: dict, texto: str) -> Extracted | None:
    """Aplica a MESMA regra de extract_unit, so' que cega a marcadores."""
    citacao, objeto = str(item.get("quote", "")), str(item.get("object", ""))
    if not citacao or not objeto:
        return None
    limpo_fonte, limpa_citacao = sem_marcadores(texto), sem_marcadores(citacao)
    posicao = limpo_fonte.find(limpa_citacao)
    if posicao < 0:
        return None
    if sem_marcadores(objeto).lower() not in limpa_citacao.lower():
        return None
    quals = []
    for qual in item.get("qualifiers") or []:
        if not isinstance(qual, dict):
            continue
        kind = str(qual.get("kind", "")).strip()
        value = str(qual.get("value", "")).strip()
        if kind and value and sem_marcadores(value).lower() in limpa_citacao.lower():
            quals.append((kind, value))
    # offsets no texto SEM marcadores: honestos para este texto, e o render nao
    # os usa. Nao os apresente como offsets do original.
    return Extracted(speaker=str(item.get("speaker", "")),
                     subject=str(item.get("subject", "")),
                     relation=str(item.get("relation", "")), object=objeto,
                     quote=citacao, start=posicao, end=posicao + len(limpa_citacao),
                     qualifiers=tuple(quals))


def main() -> None:
    alvo = json.loads((HERE / "prediction.json").read_text(
        encoding="utf-8"))["baseline_12_alvo"]["ids_que_perdem"]
    fontes, exemplos = carregar_fontes(alvo)

    print(f"{'arm':<28}{'gold antes':>11}{'gold depois':>12}"
          f"{'palavras':>10}{'->':>4}{'':>7}{'recuperados':>12}{'efic.':>8}{'->':>3}")
    # Um diretorio de cache pode conter MAIS DE UM orcamento (np16384 e np32768
    # convivem depois de uma re-medicao). Misturar os dois num arm so' fez a
    # primeira versao deste script pular perguntas em silencio e reportar "3/3"
    # como se fosse o arm inteiro. Cada (diretorio, orcamento) e' um arm.
    combinacoes = []
    for diretorio in sorted(HERE.glob("cache-*")):
        orcamentos = sorted({p.name.split(".")[2] for p in diretorio.glob("*.json")
                             if len(p.name.split(".")) > 2})
        combinacoes.extend((diretorio, orc) for orc in orcamentos)

    for diretorio, orcamento in combinacoes:
        arquivos = sorted(p for p in diretorio.glob("*.json")
                          if p.name.split(".")[2:3] == [orcamento])
        if not arquivos:
            continue
        prompt, _, modelo = diretorio.name.removeprefix("cache-").partition("-")
        rotulo = (prompt.removeprefix("extract_").split(".")[0] + "/"
                  + modelo.removeprefix("ollama_").removeprefix("vertex_"))
        if len(combinacoes) > len({d for d, _ in combinacoes}):
            rotulo = f"{rotulo}@{orcamento}"

        antes_ok = depois_ok = 0
        palavras_antes = palavras_depois = recuperados = 0
        vistos = 0
        detalhes = []
        for qid in alvo:
            do_qid = [f for f in arquivos if f.name.startswith(qid + ".")]
            if len(do_qid) != 5:
                continue                      # arm incompleto nesta pergunta
            vistos += 1
            base: list[Extracted] = []
            extra: list[Extracted] = []
            for caminho in do_qid:
                unidade = caminho.name.split(".")[1]
                texto = fontes.get((qid, unidade))
                bruto = json.loads(caminho.read_text(encoding="utf-8"))
                base.extend(Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                            for f in bruto["facts"])
                if texto is None:
                    continue
                for item, _motivo in bruto["rejected"]:
                    recuperado = reaterrar(item, texto)
                    if recuperado is not None:
                        extra.append(recuperado)
            gold = str(exemplos[qid].gold_answer)
            cena_antes, cena_depois = render(base), render(base + extra)
            a, d = match(cena_antes, gold), match(cena_depois, gold)
            antes_ok += a
            depois_ok += d
            palavras_antes += len(cena_antes.split())
            palavras_depois += len(cena_depois.split())
            recuperados += len(extra)
            if a != d:
                detalhes.append(f"{qid}:{'+' if d else '-'}")
        if not vistos:
            continue
        pa, pd = palavras_antes / vistos, palavras_depois / vistos
        ea = (antes_ok / vistos) / (pa / 1000) if pa else 0
        ed = (depois_ok / vistos) / (pd / 1000) if pd else 0
        print(f"{rotulo:<28}{antes_ok:>6}/{vistos:<4}{depois_ok:>7}/{vistos:<4}"
              f"{pa:>10.0f}{'->':>4}{pd:>7.0f}{recuperados:>12}"
              f"{ea:>8.2f}{'->':>3}{ed:>6.2f}   {' '.join(detalhes)}")

    print("\nefic. = (gold/n) / mil palavras de cena. 'recuperados' = fatos que o")
    print("grounding cego a marcadores aceita e o atual destroi.")


if __name__ == "__main__":
    main()
