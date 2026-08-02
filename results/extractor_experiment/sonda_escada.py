#!/usr/bin/env python3
"""A ESCADA: raciocinio, localizador denso e licenca de abstencao, um por vez.

O roteador (595d4bd) condiciona a REPRESENTACAO a forma da pergunta e paga
56% -> 74%. As tres coisas que definem o teto — localizador preciso, contexto
curto e RACIOCINIO — nunca rodaram juntas, e cada uma foi medida contra um
controle que nao tinha as outras duas.

  D0  o roteador como esta', re-corrigido pela V3            (controle)
  D1  + think=True e 8192 tokens SO' na rota temporal
  D2  + localizador denso qwen3/trecho top-5 na rota contagem
  D3  + licenca de abstencao no leitor das duas rotas

Cada degrau e' comparado ao ANTERIOR, nunca ao D0, e o acumulado sai separado.

POR QUE O D1 E' O PRIMEIRO: o teto de temporal e' 93% contra 71% de hoje, e dos
21 pontos ~14 sao raciocinio e ~8 evidencia — o inverso da contagem. O leitor
roda com think=False em TODAS as rotas desde sempre.

POR QUE O D3 EXISTE apesar de a licenca de abstencao ja' ter custado -15: a
hipotese nova tem mecanismo. Aquele -15 foi uma licenca GLOBAL sobre memoria de
600 a 2000 palavras de linha de fato — evidencia fraca, e o leitor se absteve de
perguntas que acertava. Com texto cru bem recuperado a evidencia e' outra, e o
custo de uma licenca deveria cair com a qualidade dela. Se nao cair, o D3 morre
e sobra que a licenca precisa de gatilho — que nao existe, porque pergunta de
abstencao e' indistinguivel pela forma.

Previsao registrada e commitada ANTES em `previsao_escada.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_escada.py [--ate=D1]
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import roteador as RT  # noqa: E402
from cache_paths import cliente_de  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIAS = ("multi-session", "temporal-reasoning")
TOKENS_CONTAGEM = 2048
# O braco do teto precisou de 8192 com think=True: com 2048 o modelo gastou tudo
# pensando e 49 de 113 respostas sairam SEM a linha esperada. Guardado, nao
# relaxado — quantas vieram sem ela continua sendo contado e impresso.
TOKENS_PENSANDO = 8192
K_DENSO = 5

# A licenca do D3. NAO e' a v1 do enumerar, que dizia "If the facts do not
# settle it, ANSWER: I don't know" e nas outras categorias virou desculpa. Esta
# exige que a memoria tenha sido LIDA e nomeia o que dizer, para que a saida
# seja reconhecivel pelo corretor em vez de virar frase livre.
LICENCA = (
    "\nIf the facts above do not contain what the question asks for, do not "
    "guess and do not answer from general knowledge: reply exactly "
    "\"not mentioned\"."
)


def _cli(tokens: int, pensar: bool):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = pensar
    return cli


def main() -> None:
    ate = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--ate=")),
               "D3")
    exemplos, notas, cru = carregar()
    cli_ex = cliente_de(MODELO, 32768, False)

    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category in CATEGORIAS and q in notas]
    rotas = {q: RT.rota(str(exemplos[q].query)) for q in alvos}
    conta = collections.Counter(rotas.values())
    print(f"{len(alvos)} perguntas em {', '.join(CATEGORIAS)}")
    print(f"  rotas: {dict(conta)}")

    # ------------------------------------------------- memorias do D0/D1/D2
    mem = {"temporal": {}, "contagem": {}, "contagem_denso": {}}
    cortou = 0
    for q in alvos:
        if rotas[q] == "temporal":
            m = RT.memoria_temporal(exemplos[q], cru[q], cli_ex)
            if m is not None:
                mem["temporal"][q] = m
        elif rotas[q] == "contagem":
            texto, mordeu = RT.memoria_contagem(exemplos[q])
            mem["contagem"][q] = texto
            cortou += mordeu
    print(f"  memoria temporal montada: {len(mem['temporal'])} de "
          f"{conta['temporal']}   contagem: {len(mem['contagem'])} de "
          f"{conta['contagem']}" + (f"   ({cortou} cortadas)" if cortou else ""))

    local = threading.local()

    def cliente(nome, tokens, pensar):
        if not hasattr(local, nome):
            setattr(local, nome, _cli(tokens, pensar))
        return getattr(local, nome)

    def responde(q, memoria, system, tokens, pensar, enumera):
        cli = cliente(f"c{tokens}{pensar}", tokens, pensar)
        bruto = L.responder(memoria, str(exemplos[q].query), cli, system)
        if enumera:
            texto, achou = extrair_resposta(bruto)
            return texto, achou
        return bruto.strip(), True

    # ---------------------------------------------------------- os degraus
    # D0 vem do arquivo do roteador: as MESMAS respostas, sem chamada nova.
    rot = json.loads((HERE / "resultados_roteador.json").read_text(
        encoding="utf-8"))["respostas"]["B_roteador"]
    respostas = {"D0": {q: rot[q] for q in alvos if q in rot}}
    faltando = [q for q in alvos if q not in rot]
    if faltando:
        print(f"  AVISO: {len(faltando)} sem resposta do roteador, fora da conta")
        alvos = [q for q in alvos if q in rot]

    sem_linha = collections.Counter()

    def degrau(nome, quais, memoria_de, system, tokens, pensar, enumera, base):
        """Copia `base` e substitui SO' as perguntas de `quais`."""
        saida = dict(respostas[base])
        with ThreadPoolExecutor(10) as pool:
            res = list(pool.map(
                lambda q: responde(q, memoria_de(q), system, tokens, pensar,
                                   enumera), quais))
        for q, (texto, achou) in zip(quais, res):
            saida[q] = texto
            sem_linha[nome] += not achou
        respostas[nome] = saida
        print(f"  {nome}: {len(quais)} respostas novas"
              + (f", {sem_linha[nome]} sem a linha esperada" if sem_linha[nome] else ""))

    temporais = [q for q in alvos if rotas[q] == "temporal" and q in mem["temporal"]]
    contagens = [q for q in alvos if rotas[q] == "contagem"]

    if ate >= "D1":
        degrau("D1", temporais, lambda q: mem["temporal"][q], L.SYSTEM_LEITOR,
               TOKENS_PENSANDO, True, False, "D0")
    if ate >= "D2":
        from denso import ordem_densa          # noqa: PLC0415
        ordens = ordem_densa([exemplos[q] for q in contagens], K_DENSO)
        for q in contagens:
            top = ordens[q]
            mem["contagem_denso"][q] = "\n\n".join(u.text for u in top)
        print(f"  denso: {statistics.mean(len(mem['contagem_denso'][q].split()) for q in contagens):.0f} "
              f"palavras/memoria contra "
              f"{statistics.mean(len(mem['contagem'][q].split()) for q in contagens):.0f} do BM25 top-20")
        degrau("D2", contagens, lambda q: mem["contagem_denso"][q],
               SYSTEM_ENUMERAR_V2, TOKENS_CONTAGEM, False, True, "D1")
    if ate >= "D3":
        degrau("D3a", temporais, lambda q: mem["temporal"][q],
               L.SYSTEM_LEITOR + LICENCA, TOKENS_PENSANDO, True, False, "D2")
        degrau("D3", contagens, lambda q: mem["contagem_denso"][q],
               SYSTEM_ENUMERAR_V2 + LICENCA, TOKENS_CONTAGEM, False, True, "D3a")

    # ------------------------------------------------------------- correcao
    graus = [g for g in ("D0", "D1", "D2", "D3") if g in respostas]
    certo = {}
    for g in graus:
        with ThreadPoolExecutor(10) as pool:
            avaliadas = list(pool.map(
                lambda q: L.corrigir(str(exemplos[q].query),
                                     str(exemplos[q].gold_answer),
                                     respostas[g][q], cliente("cor", 256, False)),
                alvos))
        certo[g] = {q: (a is True) for q, a in zip(alvos, avaliadas)}

    print(f"\n  {'degrau':<8}{'temporal':>12}{'multi':>12}{'total':>12}"
          f"{'matcher':>10}{'vs anterior':>13}")
    ids = {c: [q for q in alvos if exemplos[q].category == c] for c in CATEGORIAS}
    anterior = None
    for g in graus:
        t = sum(certo[g][q] for q in ids["temporal-reasoning"])
        m = sum(certo[g][q] for q in ids["multi-session"])
        tot = t + m
        mt = sum(match(respostas[g][q], str(exemplos[q].gold_answer))
                 for q in alvos) / len(alvos)
        d = "" if anterior is None else f"{tot - anterior:+d}"
        print(f"  {g:<8}{t:>6}/{len(ids['temporal-reasoning']):<5}"
              f"{m:>6}/{len(ids['multi-session']):<5}{tot:>6}/{len(alvos):<5}"
              f"{mt:>10.1%}{d:>13}")
        anterior = tot

    print(f"\n  BARRAS (previsao_escada.json, commitada antes)")
    if "D1" in certo:
        t0 = sum(certo["D0"][q] for q in ids["temporal-reasoning"])
        t1 = sum(certo["D1"][q] for q in ids["temporal-reasoning"])
        print(f"  D1 raciocinio na rota temporal: {t1 - t0:+d} "
              f"(morre com <= +4)  {'PASSA' if t1 - t0 > 4 else 'FALHA'}")
    if "D2" in certo:
        c1 = sum(certo["D1"][q] for q in contagens)
        c2 = sum(certo["D2"][q] for q in contagens)
        print(f"  D2 denso na rota contagem:      {c2 - c1:+d} em {len(contagens)} "
              f"(morre com <= +2)  {'PASSA' if c2 - c1 > 2 else 'FALHA'}")
    if "D3" in certo:
        a = sum(certo["D2"].values())
        b = sum(certo["D3"].values())
        print(f"  D3 licenca de abstencao:        {b - a:+d} no total "
              f"(morre se cair)  {'PASSA' if b > a else 'FALHA'}")

    destino = HERE / "resultados_escada.json"
    destino.write_text(json.dumps(
        {"n": len(alvos), "rotas": rotas, "sem_linha": dict(sem_linha),
         "certo": certo, "respostas": respostas}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
