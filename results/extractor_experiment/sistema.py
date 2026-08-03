#!/usr/bin/env python3
"""O SISTEMA, em codigo — despacho por forma, memoria por rota, leitor por rota.

POR QUE ISTO EXISTE. Os oito bracos que produziram o estado publicado (444/500)
commitaram RESULTADO SEM CODIGO — inclusive a rodada ponta a ponta das 422
(2688ca8). Os prompts de recomendacao, a rota de KU e o proprio despachante
existiam so' como saida em JSON e como cache com chave de hash. Um numero que
nao se reconstroi nao e' resultado, e' anedota com casas decimais.

O CACHE E' O VERIFICADOR. `request_fingerprint` deriva a chave do pedido REAL:
modelo, teto de saida, temperatura, semente, raciocinio, texto de instrucao e
texto de entrada. Entao se esta reconstrucao montar o pedido byte a byte igual
ao que rodou, a chave existe em `cache-leitor` e a chamada nao custa nada. Onde
der cache miss, eu diverji — e sei exatamente em que pergunta e em que rota.
Rodar com `--verificar` faz so' isso, sem gastar uma chamada.

O QUE ESTA RECONSTRUIDO E O QUE ESTA REESCRITO, declarado aqui e nao no rodape:

  RECONSTRUIDO (spec commitada, verificavel por cache-hit)
    temporal    texto cru DATADO do top-20 BM25, raciocinio, sem licenca
    contagem    texto cru do top-20 DENSO qwen3/trecho, enumerar v2 +
                licenca de abstencao, raciocinio
    tronco      texto cru do top-5 BM25, raciocinio, sem licenca
                (previsao_e2e.json, "configuracao_por_rota_declarada_antes")

  REESCRITO (o texto original nao existe em lugar nenhum)
    recomendacao  o gatilho e o prompt v2. A previsao guarda a ESPECIFICACAO
                  deles, nao o texto. O gatilho tem barra verificavel — a
                  previsao registra 25 de 30 capturadas e ZERO fora de
                  preferencia em 392 — e o prompt tem barra de acerto: o
                  publicado e' 26/30 pelo corretor oficial. Enquanto nao bater
                  as duas, isto e' uma reconstrucao candidata e vai marcada.

  ROTEADO PELO ROTULO, nao pela forma
    knowledge-update  A arquitetura publicada chama KU de rota, e o handoff diz
                      que as rotas sao "escolhidas por forma da pergunta, sem
                      olhar o rotulo do benchmark". Para KU isso NAO e' verdade:
                      nao existe gatilho de forma para "qual e a versao atual
                      deste fato", e a memoria hibrida que a fez subir DESTROI a
                      contagem (-13, medido). Entao KU e' rota por ROTULO, e os
                      69/78 dela sao numero de envelope. Fica explicito aqui
                      porque a alternativa e' publicar um total que se compara
                      com sistemas que nao veem a categoria.

Uso:
  ... sistema.py --verificar        so' impressao digital, zero chamada
  ... sistema.py --rota=tronco      idem, uma rota so'
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import corretor_oficial as CO  # noqa: E402
import leitor as L  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import (  # noqa: E402
    AGREGACAO, SYSTEM_ENUMERAR_V2, extrair_resposta)
from sonda_escada import LICENCA  # noqa: E402
from roteador import TEMPORAL  # noqa: E402

from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
from scene_memory.retrieve.base import make as make_retriever  # noqa: E402
from scene_memory.scene.answer import SYSTEM as SYSTEM_PROJETO  # noqa: E402
import scene_memory.reader.vertex  # noqa: E402,F401

MODELO = "vertex:gemini-3-flash-preview"
CHARS_MAX = 400000

# ------------------------------------------------------------------ gatilhos
#
# RECOMENDACAO. Reescrito da especificacao em previsao_rota_recomendacao.json
# ("Can you suggest", "Any tips", "Do you have any recommendations", "What
# should I") mais o alargamento de previsao_pref_v2.json ("what do you think",
# "do you think", "would it be a good idea", "could there be", "should i").
#
# A previsao registra DUAS barras que este regex tem de cumprir, e sao elas que
# dizem se a reconstrucao acertou: o gatilho estreito captura 25 das 30 de
# preferencia, e o alargado nao pode capturar NENHUMA pergunta fora de
# preferencia nas 392 restantes.
# O `[^?.!]{0,25}` entre "any" e o substantivo NAO e' enfeite: duas perguntas de
# preferencia poem um adjetivo no meio — "any HELPFUL tips" e "any DOCUMENTARY
# recommendations" — e sem a folga o gatilho parava em 28 de 30.
RECOMENDACAO_ESTREITO = re.compile("|".join([
    r"\bcan you (suggest|recommend)\b",
    r"\bany\b[^?.!]{0,25}\b(tips|suggestions|recommendations|advice|ideas)\b",
    r"\bwhat should i\b",
    r"\bwhat do you (suggest|recommend)\b",
    r"\bhow should i\b",
]), re.I)
RECOMENDACAO_ALARGADO = re.compile("|".join([
    RECOMENDACAO_ESTREITO.pattern,
    r"\bwhat do you think\b",
    r"\bdo you think\b",
    r"\bwould it be a good idea\b",
    r"\bcould there be\b",
    r"\bshould i\b",
]), re.I)

# PRECEDENCIA declarada: TEMPORAL > CONTAGEM > RECOMENDACAO > tronco. As duas
# primeiras vem de roteador.py e ja' estao medidas nas duas direcoes; a
# recomendacao entra DEPOIS delas porque "how many ... should i" e' contagem.
ROTAS = ("temporal", "contagem", "recomendacao", "tronco")

# Vai dentro do JSON de saida. Este arquivo tem o nome mais obvio da pasta e ja'
# foi usado como linha de base por engano, medindo um delta 86 pontos inflado.
AVISO = (
    "NAO use este arquivo como linha de base. Ele e' a reconstrucao verificavel "
    "da configuracao ANTERIOR (375/422). O estado atual do sistema e' 461/500 e "
    "esta' em resultados_estado_atual.json, gerado por estado_atual.py. "
    "Deste arquivo, o campo `rotas` continua valendo (bate com o estado atual, "
    "zero divergencias nas 422); `certo` e `respostas` nao."
)


def rota(pergunta: str, alargado: bool = True) -> str:
    """A rota desta pergunta. Funcao SO' do texto — nenhum rotulo do benchmark."""
    texto = str(pergunta)
    if TEMPORAL.search(texto):
        return "temporal"
    if AGREGACAO.search(texto):
        return "contagem"
    gatilho = RECOMENDACAO_ALARGADO if alargado else RECOMENDACAO_ESTREITO
    if gatilho.search(texto):
        return "recomendacao"
    return "tronco"


# ------------------------------------------------------------------ memorias
K = {"temporal": 20, "contagem": 20, "recomendacao": 5, "tronco": 5}


def _dig(t: str) -> str:
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def _npz(nome: str):
    import numpy as np  # noqa: PLC0415
    z = np.load(HERE / "cache-embeddings" / nome, allow_pickle=False)
    return dict(zip(z["chaves"].tolist(), z["vetores"]))


class Denso:
    """A ordem densa qwen3/trecho, dos vetores ja' pagos em cache-embeddings.

    Mesma montagem de `acerto_embeddings.py` — pontuacao de uma unidade e' o
    MAXIMO sobre os trechos dela, e o desempate e' a ordem original. Copiar a
    formula em vez de importar seria o defeito que a impressao digital existe
    para eliminar, entao ela e' importada de la'.
    """

    # DOIS pares de arquivos, nao um. O braco de cobertura pagou os vetores das
    # perguntas de contagem de multi-sessao; o braco "denso em temporal" (que
    # mediu -1 e foi descartado COMO ROTA) pagou os das temporais. A rota de
    # contagem captura 6 perguntas de categoria temporal, e elas so' existem no
    # segundo par. Carregar so' o primeiro derrubava essas 6 para BM25 e dava 26
    # fallbacks contra os 20 que a rodada e2e registrou — a diferenca era
    # exatamente 6.
    ARQUIVOS = (("qwen3-0.6b-trecho.npz", "qwen3-0.6b-consulta-trecho.npz"),
                ("qwen3-0.6b-temporal-trecho.npz",
                 "qwen3-0.6b-temporal-consulta-trecho.npz"))

    def __init__(self) -> None:
        self.vet, self.cons = {}, {}
        for trecho, consulta in self.ARQUIVOS:
            self.vet.update(_npz(trecho))
            self.cons.update(_npz(consulta))

    def ordem(self, exemplo) -> list[int] | None:
        """None quando os vetores desta pergunta nao foram pagos.

        O cache de embeddings so' cobre as perguntas de contagem de
        multi-sessao — o braco que o produziu (acerto_embeddings.py) filtrou por
        categoria. A rota de contagem captura 135 perguntas, 22 delas fora
        daquela populacao. A rodada e2e registrou `fallback: 20`, entao ela
        tambem caiu para BM25 nesses casos; devolver None aqui e deixar a
        memoria decidir e' o que reproduz aquele comportamento em vez de
        inventar um embedding.
        """
        import numpy as np  # noqa: PLC0415
        from acerto_embeddings import INSTRUCAO  # noqa: PLC0415
        from cobertura_embeddings import trechos  # noqa: PLC0415
        try:
            cv = self.cons[_dig(INSTRUCAO + str(exemplo.query))]
            pontos = [float((np.stack([self.vet[_dig(t)]
                                       for t in trechos(u.text)]) @ cv).max())
                      for u in exemplo.units]
        except KeyError:
            return None
        return sorted(range(len(pontos)), key=lambda i: (-pontos[i], i))


def memoria(rota_nome: str, exemplo, cru_item, denso: Denso | None):
    """(texto da memoria, o corte mordeu?, caiu para BM25?), ou None.

    None so' na rota temporal sem datas alinhadas — a mesma guarda de
    `roteador.memoria_temporal`, porque prefixar a data de outra sessao e' pior
    que nao ter data.
    """
    k = min(K[rota_nome], len(exemplo.units))
    caiu = False
    if rota_nome == "contagem":
        ordem = denso.ordem(exemplo) if denso is not None else None
        if ordem is None:
            caiu = True
            por_id = {u.id: u for u in exemplo.units}
            top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
                exemplo.units, exemplo.query, k)]
        else:
            top = [exemplo.units[i] for i in ordem[:k]]
        texto = "\n\n".join(u.text for u in top)
    elif rota_nome == "temporal":
        datas = cru_item.get("haystack_dates") or []
        if len(datas) != len(exemplo.units):
            return None                      # guarda de roteador.memoria_temporal
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
            exemplo.units, exemplo.query, k)]
        hoje = str(cru_item.get("question_date", "")).split(" (")[0]
        texto = "\n\n".join(
            [f"Today: {hoje}"]
            + [f"[{datas[u.ts].split(' (')[0]}]\n{u.text}" for u in top])
    else:
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id] for r in make_retriever("bm25").retrieve(
            exemplo.units, exemplo.query, k)]
        texto = "\n\n".join(u.text for u in top)
    return texto[:CHARS_MAX], len(texto) > CHARS_MAX, caiu


# ------------------------------------------------------------------- leitores
#
# O PROMPT DE RECOMENDACAO V2, REESCRITO. O texto original nao existe em lugar
# nenhum do repositorio; o que existe e' a especificacao em previsao_pref_v2.json
# — cobre pedido de OPINIAO alem de sugestao, permite usar VARIOS detalhes
# previos, proibe conselho generico, tres frases. E a barra que ele tem de
# cumprir: 26/30 pelo corretor oficial.
SYSTEM_RECOMENDACAO_V2 = SYSTEM_PROJETO.replace(
    "Answer with ONLY the value, no explanation.",
    "The user is asking for a suggestion, a recommendation or your opinion. "
    "Answer in at most three sentences, and anchor the answer in what the user "
    "has told you before: name the specific object, ingredient, place, device "
    "or plan from the facts above, and use ALL of the prior details that apply, "
    "not just one. Avoid what the user said they do not want. Do NOT give "
    "generic advice that any person would get — advice that does not use this "
    "user's own details is wrong here.")

LEITOR = {
    "temporal": (SYSTEM_PROJETO, 8192, True),
    "contagem": (SYSTEM_ENUMERAR_V2 + LICENCA, 8192, True),
    "recomendacao": (SYSTEM_RECOMENDACAO_V2, 8192, True),
    "tronco": (SYSTEM_PROJETO, 8192, True),
}


def cliente(tokens: int, pensar: bool):
    cli = set_token_budget(make_client(MODELO), tokens)
    cli.think = pensar
    return cli


def pedido(rota_nome: str, texto_memoria: str, pergunta: str):
    """(cliente, system, user) — o pedido EXATO que esta rota faz."""
    system, tokens, pensar = LEITOR[rota_nome]
    return cliente(tokens, pensar), system, L.user_leitor(texto_memoria, pergunta)


# ------------------------------------------------------------------- rodada
def responder(rota_nome: str, texto_memoria: str, pergunta: str) -> tuple[str, bool]:
    """(resposta que vai ao corretor, veio com a linha ANSWER?).

    So' a rota de contagem pede a linha `ANSWER:` — e' o enumerar v2 que a pede.
    Mandar o rascunho inteiro ao corretor nas outras rotas seria mudar o que se
    corrige, entao a extracao segue o prompt e nao a rota "por seguranca".
    """
    cli, system, user = pedido(rota_nome, texto_memoria, pergunta)
    bruto = L._chamar(L.CACHE_RESPOSTA, cli, system, user)
    if rota_nome == "contagem":
        return extrair_resposta(bruto)
    return (bruto or "").strip(), True


def corrigir_oficial(cli, categoria: str, qid: str, pergunta: str, gold: str,
                     resposta: str) -> bool:
    """O corretor OFICIAL. system vazio e prompt inteiro no user — recuperado
    por impressao digital em teto_oficial.py, nao suposto."""
    prompt = CO.prompt_oficial(categoria, pergunta, gold, resposta,
                               abstention=qid.endswith("_abs"))
    return CO.nota_oficial(L._chamar(L.CACHE_NOTA, cli, "", prompt))


def rodar() -> None:
    """As 422 pelo sistema roteado, corrigidas pelo criterio oficial."""
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    exemplos, notas, cru = carregar()
    alvos = sorted(notas)
    rotas = {q: rota(str(exemplos[q].query)) for q in alvos}
    denso = Denso()

    memorias, fora = {}, []
    for q in alvos:
        m = memoria(rotas[q], exemplos[q], cru[q], denso)
        if m is None:
            fora.append(q)
            continue
        memorias[q] = m[0]
    qids = [q for q in alvos if q in memorias]
    print(f"{len(qids)} perguntas"
          + (f", {len(fora)} sem datas alinhadas na rota temporal" if fora else ""))

    with ThreadPoolExecutor(12) as pool:
        saidas = list(pool.map(
            lambda q: responder(rotas[q], memorias[q], str(exemplos[q].query)),
            qids))
    respostas = {q: s[0] for q, s in zip(qids, saidas)}
    sem_linha = sum(1 for q, s in zip(qids, saidas)
                    if rotas[q] == "contagem" and not s[1])

    cli = cliente(256, False)
    with ThreadPoolExecutor(12) as pool:
        certo = dict(zip(qids, pool.map(
            lambda q: corrigir_oficial(cli, notas[q]["categoria"], q,
                                       str(exemplos[q].query),
                                       str(exemplos[q].gold_answer),
                                       respostas[q]),
            qids)))

    # Perguntas fora da conta contam como ERRO, nunca somem: a rodada e2e
    # publicou sobre as 422 e descontar as sem-data inflaria a taxa.
    for q in fora:
        certo[q] = False

    PUBLICADO = {"multi-session": 115, "single-session-assistant": 56,
                 "single-session-preference": 26, "single-session-user": 64,
                 "temporal-reasoning": 114}
    n = collections.Counter()
    c = collections.Counter()
    for q in alvos:
        n[notas[q]["categoria"]] += 1
        c[notas[q]["categoria"]] += bool(certo[q])
    print(f"\n{'categoria':<28}{'reconstruido':>14}{'publicado':>11}{'delta':>7}")
    for cat in sorted(n):
        print(f"{cat:<28}{c[cat]:>7}/{n[cat]:<6}{PUBLICADO[cat]:>11}"
              f"{c[cat]-PUBLICADO[cat]:>+7}")
    tot, tn = sum(c.values()), sum(n.values())
    print(f"{'TOTAL':<28}{tot:>7}/{tn:<6}{sum(PUBLICADO.values()):>11}"
          f"{tot-sum(PUBLICADO.values()):>+7}")
    print(f"\nrespostas sem linha ANSWER na contagem: {sem_linha}")

    por_rota = collections.Counter()
    nr = collections.Counter()
    for q in alvos:
        nr[rotas[q]] += 1
        por_rota[rotas[q]] += bool(certo[q])
    print(f"\n{'rota':<14}{'acerto':>12}")
    for r in ROTAS:
        if nr[r]:
            print(f"{r:<14}{por_rota[r]:>6}/{nr[r]:<5} {por_rota[r]/nr[r]:>4.0%}")

    destino = HERE / "resultados_sistema.json"
    destino.write_text(json.dumps(
        {"_AVISO": AVISO,
         "certo": certo, "respostas": respostas, "rotas": rotas,
         "fallback": sum(1 for q in qids if rotas[q] == "contagem"
                         and denso.ordem(exemplos[q]) is None),
         "sem_linha_answer": sem_linha, "sem_datas": fora,
         "por_categoria": {k: [c[k], n[k]] for k in n}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"escrito em {destino.name}")


# --------------------------------------------------------------- verificacao
def verificar(rota_alvo: str | None = None) -> None:
    """Impressao digital contra cache-leitor. ZERO chamada de modelo."""
    exemplos, notas, cru = carregar()
    alvos = [q for q in sorted(notas)]
    rotas = {q: rota(str(exemplos[q].query)) for q in alvos}

    print(f"{len(alvos)} perguntas")
    conta = collections.Counter(rotas.values())
    print(f"  rotas: {dict(sorted(conta.items()))}\n")

    # ---- barra do gatilho de recomendacao, declarada na previsao original
    pref = [q for q in alvos if notas[q]["categoria"] == "single-session-preference"]
    fora = [q for q in alvos if q not in pref]
    est = sum(1 for q in pref if RECOMENDACAO_ESTREITO.search(str(exemplos[q].query)))
    ala = sum(1 for q in pref if RECOMENDACAO_ALARGADO.search(str(exemplos[q].query)))
    fp_est = [q for q in fora if RECOMENDACAO_ESTREITO.search(str(exemplos[q].query))]
    fp_ala = [q for q in fora if RECOMENDACAO_ALARGADO.search(str(exemplos[q].query))]
    print(f"gatilho de recomendacao (barra: estreito 25/30, ZERO fora em {len(fora)})")
    print(f"  estreito : {est}/30 em preferencia, {len(fp_est)} fora"
          f"   {'BATE' if est == 25 and not fp_est else 'NAO BATE'}")
    print(f"  alargado : {ala}/30 em preferencia, {len(fp_ala)} fora")
    if fp_ala:
        for q in fp_ala[:6]:
            print(f"    fora: [{notas[q]['categoria']}] {str(exemplos[q].query)[:90]}")

    denso = None
    try:
        denso = Denso()
    except (FileNotFoundError, ImportError) as err:
        print(f"\n  SEM ordem densa ({err}) — rota contagem fica fora")

    print()
    tab = collections.defaultdict(lambda: [0, 0, 0])   # rota -> [hit, total, fora]
    caiu_bm25 = 0
    faltando = collections.defaultdict(list)
    for q in alvos:
        r = rotas[q]
        if rota_alvo and r != rota_alvo:
            continue
        m = memoria(r, exemplos[q], cru[q], denso)
        if m is None:
            tab[r][2] += 1
            continue
        caiu_bm25 += m[2]
        cli, system, user = pedido(r, m[0], str(exemplos[q].query))
        fp = request_fingerprint(cli, system, user)
        tab[r][1] += 1
        if (L.CACHE_RESPOSTA / f"{fp}.json").exists():
            tab[r][0] += 1
        else:
            faltando[r].append(q)

    print(f"{'rota':<14}{'cache hit':>12}{'total':>8}{'fora':>7}")
    for r in ROTAS:
        h, t, f = tab[r]
        if not t and not f:
            continue
        print(f"{r:<14}{h:>7} {h/max(t,1):>4.0%}{t:>8}{f:>7}")
    h = sum(v[0] for v in tab.values())
    t = sum(v[1] for v in tab.values())
    print(f"{'TOTAL':<14}{h:>7} {h/max(t,1):>4.0%}{t:>8}")
    print(f"\nfallback denso->bm25 na contagem: {caiu_bm25}"
          f"   (a rodada e2e registrou 20)")
    print("cache hit = o pedido bate BYTE A BYTE com o que ja' rodou.")
    for r in ROTAS:
        if faltando[r]:
            print(f"  {r}: {len(faltando[r])} divergem, ex. {faltando[r][:3]}")


if __name__ == "__main__":
    if "--rodar" in sys.argv:
        rodar()
    else:
        alvo = next((a.split("=", 1)[1] for a in sys.argv[1:]
                     if a.startswith("--rota=")), None)
        verificar(alvo)
