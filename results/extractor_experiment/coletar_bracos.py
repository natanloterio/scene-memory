#!/usr/bin/env python3
"""Um lugar so' enumera os BRACOS PUBLICADOS e as respostas que cada um deu.

Existe porque a re-correcao precisa exatamente do que ja' foi publicado, e
reconstruir isso a mao em cada script seria a mesma armadilha que a impressao
digital do cache existe para eliminar: dois lugares montando a mesma coisa e
divergindo em silencio.

Um braco e' qualquer no' de um `resultados_*.json` que tenha, lado a lado, o
mapa de respostas (`respostas`) e o mapa de notas por pergunta (`certo` ou
`por_pergunta`). Quem nao guardou o TEXTO da resposta nao pode ser re-corrigido
sem chamar o leitor de novo — e' relatado como ausente, nunca reconstruido.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

NOTAS = ("certo", "por_pergunta")


def _bracos_no(no, arquivo: str, caminho: str, saida: list) -> None:
    if not isinstance(no, dict):
        return
    respostas = no.get("respostas")
    notas = next((no[k] for k in NOTAS if isinstance(no.get(k), dict)), None)
    if isinstance(respostas, dict) and isinstance(notas, dict):
        saida.append({
            "arquivo": arquivo,
            "braco": f"{arquivo.replace('resultados_', '').replace('.json', '')}"
                     f"{caminho}",
            "respostas": respostas,
            "antes": notas,
        })
    for chave, valor in no.items():
        if chave in ("respostas",) + NOTAS:
            continue
        _bracos_no(valor, arquivo, f"{caminho}/{chave}", saida)


def bracos() -> list[dict]:
    saida: list[dict] = []
    for arquivo in sorted(HERE.glob("resultados_*.json")):
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        if isinstance(dados, list):          # benchmark_completo: lista de itens
            saida.append({
                "arquivo": arquivo.name,
                "braco": arquivo.stem.replace("resultados_", ""),
                "respostas": {i["id"]: i["resposta"] for i in dados},
                "antes": {i["id"]: i["certo_corretor"] for i in dados},
            })
            continue
        _bracos_no(dados, arquivo.name, "", saida)
    return saida


def sem_texto() -> list[str]:
    """Arquivos publicados que guardaram nota mas NAO o texto da resposta."""
    fora = []
    for arquivo in sorted(HERE.glob("resultados_*.json")):
        texto = arquivo.read_text(encoding="utf-8")
        if '"respostas"' not in texto and '"resposta"' not in texto:
            fora.append(arquivo.name)
    return fora


if __name__ == "__main__":
    todos = bracos()
    print(f"{len(todos)} bracos com texto de resposta")
    for b in todos:
        print(f"  {b['braco']:<52}{len(b['respostas']):>5}")
    print("\nsem texto de resposta (nao re-corrigivel sem chamar o leitor):")
    for nome in sem_texto():
        print(f"  {nome}")
