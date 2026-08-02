#!/usr/bin/env python3
"""Auto-consistencia na contagem: tres sorteios do leitor e voto, nas 113.

Onze intervencoes em REPRESENTACAO ja morreram nesta categoria. Este braco nao
toca no que o leitor ve — mesma memoria, mesmo prompt, mesmo orcamento de saida.
Toca em quantas vezes ele le.

O sinal a favor ja estava medido: top-20 e top-todas acertam 79 CADA, com uniao
87. Dezesseis perguntas viram quando so' o contexto muda — parte do erro nao e o
leitor ser incapaz, e ele ser instavel.

TRES DECISOES QUE VEM DE DEFEITO PAGO, NAO DE PREFERENCIA:

1. O CACHE VARIA PELO PEDIDO, NAO POR DIRETORIO. Temperatura e semente entram no
   corpo da requisicao, e `request_fingerprint` deriva a chave do pedido real:
   cada sorteio ganha chave propria no MESMO cache-leitor. Diretorio por sorteio
   seria mais fragil — dois diretorios com a mesma chave e exatamente como se le
   o cache errado em silencio.

2. O CONTROLE E REGRADUADO. O 79/113 publicado saiu do corretor V1, que morreu
   as 12:56 de hoje por recusar contagem CERTA contra gabarito que enumera — o
   furo que mais bate justamente nesta categoria. Medir o tratamento com o V2
   contra um controle do V1 seria trocar a regua e o tratamento na mesma rodada.
   As mesmas respostas do controle sao regraduadas com o V2 (113/113 em cache,
   custo zero) e a barra e esse numero.

3. A MEMORIA E VERIFICADA CONTRA O CACHE ANTES DE GASTAR. Se o pedido GULOSO do
   controle (T=0, semente 42) nao estiver em cache para as 113, o texto que
   montei nao e o do controle e o braco PARA. Sem isso eu compararia duas
   memorias diferentes e chamaria de efeito do voto.

Previsao registrada e commitada ANTES em `previsao_autoconsistencia.json`.

Uso: /home/loterio/anaconda3/bin/python3 .../sonda_autoconsistencia.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
from alvos_acervo import carregar_tudo  # noqa: E402
from sonda_enumerar import AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta  # noqa: E402

from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import make_client, set_token_budget  # noqa: E402
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CATEGORIA = "multi-session"
# Identicos a celula top-20 de resultados_texto_recuperado_20_999.json.
K, TOKENS, CHARS_MAX = 20, 2048, 600000
# Declarados na previsao, antes de rodar.
SORTEIOS = (("A", 101), ("B", 202), ("C", 303))
TEMPERATURA = 0.7

NUM = re.compile(r"-?\d[\d,]*\.?\d*")
PONTAS = re.compile(r"^[\s\W_]+|[\s\W_]+$")


def cliente(temperatura: float, semente: int):
    cli = set_token_budget(make_client(MODELO), TOKENS)
    cli.think = False
    cli.temperature = temperatura
    cli.seed = semente
    return cli


def chave_de_voto(resposta: str) -> str:
    """A chave declarada ANTES: o primeiro numero, ou o texto normalizado.

    Duas respostas que digam o mesmo numero com palavras diferentes ("3" e "3
    weddings") caem na mesma chave de proposito — a pergunta e de quantidade.
    Sem numero nenhum, vale o texto normalizado.
    """
    limpo = str(resposta or "").replace("$", "").replace(" ", " ")
    achado = NUM.search(limpo)
    if achado:
        try:
            return f"n:{float(achado.group().replace(',', '').rstrip('.')):g}"
        except ValueError:
            pass
    return "t:" + PONTAS.sub("", limpo.lower())


def votar(chaves: list[str]) -> int:
    """Indice do sorteio vencedor. Empate 1-1-1 -> sorteio A (declarado antes)."""
    contagem = Counter(chaves)
    vencedora, quantas = contagem.most_common(1)[0]
    if quantas == 1:                      # tres chaves distintas: sem moda
        return 0
    return chaves.index(vencedora)


def main() -> None:
    exemplos, bruto = carregar_tudo()
    alvos = [q for q in sorted(exemplos)
             if exemplos[q].category == CATEGORIA
             and AGREGACAO.search(str(exemplos[q].query))]
    retriever = make_retriever("bm25")

    memorias, cobertura, cortados = {}, {}, 0
    for qid in alvos:
        exemplo = exemplos[qid]
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id] for r in retriever.retrieve(
            exemplo.units, exemplo.query, min(K, len(exemplo.units)))]
        texto = "\n\n".join(u.text for u in top)
        if len(texto) > CHARS_MAX:
            cortados += 1
            texto = texto[:CHARS_MAX]
        memorias[qid] = texto
        ouro = set(bruto[qid].get("answer_session_ids", []))
        cobertura[qid] = ouro.issubset({u.session_id for u in top})

    print(f"{CATEGORIA} · contagem: {len(alvos)} perguntas, texto cru do top-{K}, "
          f"{statistics.mean(len(memorias[q].split()) for q in alvos):.0f} palavras, "
          f"cobertura completa {statistics.mean(cobertura.values()):.0%}"
          + (f", {cortados} cortados" if cortados else ""), flush=True)

    # --- GUARDA 3: a memoria e byte a byte a do controle? -------------------
    guloso = cliente(0.0, 42)
    batem = sum(L._cache(L.CACHE_RESPOSTA, guloso, SYSTEM_ENUMERAR_V2,
                         L.user_leitor(memorias[q], str(exemplos[q].query))).exists()
                for q in alvos)
    print(f"  verificacao: {batem}/{len(alvos)} pedidos gulosos do controle "
          f"ja em cache", flush=True)
    if batem != len(alvos):
        sys.exit(f"PARADO: {len(alvos) - batem} pedidos nao batem com o controle. "
                 f"O texto montado aqui nao e o do braco top-20 — comparar os "
                 f"dois mediria memoria, nao voto.")

    local = threading.local()

    def _cli(nome, semente, temperatura):
        if not hasattr(local, "c"):
            local.c = {}
        if nome not in local.c:
            local.c[nome] = cliente(temperatura, semente)
        return local.c[nome]

    def _ler(qid, nome, semente):
        """Le, e registra o finish_reason quando a chamada e NOVA."""
        cli = _cli(nome, semente, TEMPERATURA)
        user = L.user_leitor(memorias[qid], str(exemplos[qid].query))
        novo = not L._cache(L.CACHE_RESPOSTA, cli, SYSTEM_ENUMERAR_V2, user).exists()
        texto = L.responder(memorias[qid], str(exemplos[qid].query), cli,
                            SYSTEM_ENUMERAR_V2)
        return texto, (cli.last_finish_reason if novo else None)

    def corretor():
        return _cli("corretor", 42, 0.0)

    def _corrigir(qid, resposta):
        return L.corrigir(str(exemplos[qid].query), str(exemplos[qid].gold_answer),
                          resposta, corretor())

    # --- os tres sorteios ---------------------------------------------------
    sorteios = {}
    for nome, semente in SORTEIOS:
        with ThreadPoolExecutor(10) as pool:
            saida = list(pool.map(lambda q: _ler(q, nome, semente), alvos))
        brutas = [s[0] for s in saida]
        finais = Counter(s[1] for s in saida if s[1] is not None)
        pares = [extrair_resposta(b) for b in brutas]
        respostas = {q: p[0] for q, p in zip(alvos, pares)}
        sem_linha = [q for q, p in zip(alvos, pares) if not p[1]]
        with ThreadPoolExecutor(10) as pool:
            notas = list(pool.map(lambda q: _corrigir(q, respostas[q]), alvos))
        sorteios[nome] = {
            "semente": semente,
            "temperatura": TEMPERATURA,
            "respostas": respostas,
            "chaves": {q: chave_de_voto(respostas[q]) for q in alvos},
            "certo": {q: (n is True) for q, n in zip(alvos, notas)},
            "abstencoes": sum(n is None for n in notas),
            "sem_linha_answer": len(sem_linha),
            "sem_linha_ids": sem_linha,
            "finish_reason_chamadas_novas": dict(finais),
            "matcher": sum(match(respostas[q], str(exemplos[q].gold_answer))
                           for q in alvos),
        }
        s = sorteios[nome]
        print(f"  sorteio {nome} (semente {semente}): "
              f"{sum(s['certo'].values())}/{len(alvos)}   "
              f"sem linha ANSWER {s['sem_linha_answer']}   "
              f"abstencoes do corretor {s['abstencoes']}   "
              f"finish novos {dict(finais) or '(tudo em cache)'}", flush=True)

    # --- o voto -------------------------------------------------------------
    nomes = [n for n, _ in SORTEIOS]
    voto_resp, perfil = {}, Counter()
    for q in alvos:
        chaves = [sorteios[n]["chaves"][q] for n in nomes]
        vencedor = votar(chaves)
        voto_resp[q] = sorteios[nomes[vencedor]]["respostas"][q]
        distintas = len(set(chaves))
        perfil["3-0 unanime" if distintas == 1
               else "2-1 maioria" if distintas == 2 else "1-1-1 sem moda"] += 1
    with ThreadPoolExecutor(10) as pool:
        notas = list(pool.map(lambda q: _corrigir(q, voto_resp[q]), alvos))
    voto = {"respostas": voto_resp,
            "certo": {q: (n is True) for q, n in zip(alvos, notas)},
            "abstencoes": sum(n is None for n in notas),
            "matcher": sum(match(voto_resp[q], str(exemplos[q].gold_answer))
                           for q in alvos),
            "perfil": dict(perfil)}

    # --- o controle, regraduado com o corretor V2 ---------------------------
    base = json.loads((HERE / "resultados_texto_recuperado_20_999.json").read_text(
        encoding="utf-8"))["top20"]
    with ThreadPoolExecutor(10) as pool:
        notas_v2 = list(pool.map(lambda q: _corrigir(q, base["respostas"][q]), alvos))
    controle = {"certo_v1": {q: base["certo"][q] for q in alvos},
                "certo_v2": {q: (n is True) for q, n in zip(alvos, notas_v2)},
                "matcher": sum(match(base["respostas"][q], str(exemplos[q].gold_answer))
                               for q in alvos)}

    n = len(alvos)
    c1 = sum(controle["certo_v1"].values())
    c2 = sum(controle["certo_v2"].values())
    cada = [sum(sorteios[nm]["certo"].values()) for nm in nomes]
    media = statistics.mean(cada)
    v = sum(voto["certo"].values())
    uniao = sum(any(sorteios[nm]["certo"][q] for nm in nomes) for q in alvos)
    inter = sum(all(sorteios[nm]["certo"][q] for nm in nomes) for q in alvos)

    print(f"\n  {'':<40}{'corretor V2':>14}{'matcher':>10}")
    print(f"  {'controle guloso T=0 (corretor V1)':<40}{c1:>7}/{n} = {c1/n:>3.0%}"
          f"{controle['matcher']:>7}/{n}")
    print(f"  {'controle guloso T=0 (corretor V2) = BARRA':<40}{c2:>7}/{n} = {c2/n:>3.0%}"
          f"{controle['matcher']:>7}/{n}")
    for nm, c in zip(nomes, cada):
        print(f"  {f'sorteio {nm} (T={TEMPERATURA})':<40}{c:>7}/{n} = {c/n:>3.0%}"
              f"{sorteios[nm]['matcher']:>7}/{n}")
    print(f"  {'media dos tres sorteios':<40}{media:>7.1f}/{n} = {media/n:>3.0%}")
    print(f"  {'VOTO das tres':<40}{v:>7}/{n} = {v/n:>3.0%}"
          f"{voto['matcher']:>7}/{n}")
    print(f"  {'uniao (ao menos um sorteio certo)':<40}{uniao:>7}/{n} = {uniao/n:>3.0%}")
    print(f"  {'intersecao (os tres certos)':<40}{inter:>7}/{n} = {inter/n:>3.0%}")
    print(f"\n  perfil do voto: {dict(perfil)}")

    unanimes = perfil["3-0 unanime"]
    print(f"\n  BARRAS (previsao_autoconsistencia.json, commitada antes)")
    print(f"  VOID se >= 108 unanimes: {unanimes} unanimes -> "
          f"{'VOID' if unanimes >= 108 else 'houve amostragem, o braco vale'}")
    cortou = any(sorteios[nm]["finish_reason_chamadas_novas"].get("MAX_TOKENS", 0)
                 and sorteios[nm]["sem_linha_answer"] > 5 for nm in nomes)
    print(f"  VOID se algum sorteio > 5 sem ANSWER com MAX_TOKENS: "
          f"{'VOID' if cortou else 'nao'}")
    print(f"  PRIMARIA  voto {v} vs media dos sorteios {media:.1f}: {v - media:+.1f}"
          f"   morre com <= +2: {'PASSA' if v - media >= 3 else 'FALHA'}")
    print(f"  ADOCAO    voto {v} vs controle regraduado {c2}: {v - c2:+d}"
          f"   morre com <= 84: {'PASSA' if v >= 85 else 'FALHA'}")
    print(f"  confirma forte com voto >= 88: {'SIM' if v >= 88 else 'nao'}")

    # Cobertura separa "a busca falhou" de "o leitor falhou" — mesmo corte das
    # outras celulas de texto cru, para o voto ser lido no lugar certo.
    com = [q for q in alvos if cobertura[q]]
    sem = [q for q in alvos if not cobertura[q]]
    print(f"\n  com o ouro completo ({len(com)}): controle "
          f"{sum(controle['certo_v2'][q] for q in com)}   "
          f"voto {sum(voto['certo'][q] for q in com)}   "
          f"uniao {sum(any(sorteios[nm]['certo'][q] for nm in nomes) for q in com)}")
    print(f"  sem ({len(sem)}): controle {sum(controle['certo_v2'][q] for q in sem)}   "
          f"voto {sum(voto['certo'][q] for q in sem)}   "
          f"uniao {sum(any(sorteios[nm]['certo'][q] for nm in nomes) for q in sem)}")

    destino = HERE / "resultados_autoconsistencia.json"
    destino.write_text(json.dumps({
        "n": n, "config": f"texto cru top-{K}, enumerar_v2, {TOKENS} tokens",
        "controle": controle, "sorteios": sorteios, "voto": voto,
        "resumo": {"controle_v1": c1, "controle_v2": c2, "sorteios": cada,
                   "media_sorteios": media, "voto": v, "uniao": uniao,
                   "intersecao": inter, "unanimes": unanimes,
                   "cobertura_completa": statistics.mean(cobertura.values())},
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nescrito em {destino.name}")


if __name__ == "__main__":
    main()
