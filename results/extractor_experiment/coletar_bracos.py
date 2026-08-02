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
    # Um arquivo pode agrupar VARIOS bracos sob a mesma chave: `resultados_
    # roteador.json` guarda {"respostas": {"A_tronco": {qid: texto}, ...}} com
    # `certo` na mesma forma. A versao anterior tratava isso como um braco so' e
    # morria com "unhashable type: dict" ao montar o par (pergunta, resposta).
    # Descer um nivel e' o certo, e nao pular: o roteador e' o resultado mais
    # recente da bancada e ficaria fora da re-correcao em silencio.
    if (isinstance(respostas, dict) and isinstance(notas, dict)
            and respostas and all(isinstance(v, dict) for v in respostas.values())
            and set(respostas) == set(notas)):
        for sub in sorted(respostas):
            _bracos_no({"respostas": respostas[sub], "certo": notas[sub]},
                       arquivo, f"{caminho}/{sub}", saida)
        return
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


def _tem_notas_por_pergunta(no) -> bool:
    if isinstance(no, dict):
        if any(isinstance(no.get(k), dict) and no[k] and
               all(v is None or isinstance(v, bool) for v in no[k].values())
               for k in NOTAS):
            return True
        return any(_tem_notas_por_pergunta(v) for v in no.values())
    if isinstance(no, list):
        return any(_tem_notas_por_pergunta(v) for v in no)
    return False


def sem_texto() -> list[str]:
    """Publicados que guardaram NOTA por pergunta mas NAO o texto da resposta.

    O criterio e' esse e nao "o arquivo nao tem a palavra respostas": um
    arquivo sem nota por pergunta nao e' um braco perdido, e' outra coisa —
    listar todos os dois juntos faria a saida acusar de irrecuperavel ate' o
    proprio resultado desta rodada.
    """
    fora = []
    for arquivo in sorted(HERE.glob("resultados_*.json")):
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        if _tem_notas_por_pergunta(dados) and '"respostas"' not in \
                arquivo.read_text(encoding="utf-8"):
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
