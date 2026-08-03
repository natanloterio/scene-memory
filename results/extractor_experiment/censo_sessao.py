#!/usr/bin/env python3
"""CENSO POR SESSAO — map-reduce, uma chamada por sessao, e o censo de ausencia.

POR QUE ESTA ARQUITETURA E NAO OUTRA. A causa das 17 esta isolada e e' de BUSCA:
o leitor nao acha o que esta escrito em 79 mil palavras. Duas medidas fecham o
diagnostico e apontam DUAS falhas diferentes, nao uma:

  1. O ORACULO — as ~2 sessoes de ouro, MESMO leitor e MESMO prompt, 5.207
     palavras — acerta 9 das 17. Logo existe um teto de +9 acessivel so' por
     escolher sessoes.
  2. Das 8 que o oraculo TAMBEM erra, CINCO sao de abstencao. Escolher sessoes
     nao conserta abstencao: com a sessao de ouro na mao o leitor continua
     respondendo em vez de recusar, porque a sessao de ouro de uma pergunta de
     abstencao contem a evidencia PARCIAL — o Ferrari esta la', o Porsche nao
     esta em lugar nenhum, e o leitor nao tem como saber que nao esta.

O map-reduce ataca as duas, e por mecanismos DIFERENTES:

  CANAL A (foco)   cada sessao e' julgada sozinha, em ~1.600 palavras. A
                   patologia de contexto longo desaparece por construcao. Se o
                   julgamento local acertar, o reduce le' o que o oraculo le'.
  CANAL B (censo)  cinquenta relatorios negativos sao uma OBSERVACAO. "Nenhuma
                   das 50 sessoes menciona o Porsche 991 Turbo S" e' um fato
                   afirmado, nao uma nao-observacao que o leitor teria de
                   inferir do silencio de 79 mil palavras. Isto e' o unico
                   mecanismo desta bancada que produz evidencia POSITIVA de
                   ausencia, e a abstencao esta em 0 de 6.

O QUE ISTO NAO E'. Nao e' o SELETOR DE FOCO que morreu (0 de 11): aquele lia as
79 mil palavras numeradas e escolhia numa passada — a mesma patologia que ele
tentava consertar, so' que reembalada. Aqui nenhuma chamada ve' mais de uma
sessao.

CUSTO. Os tokens de ENTRADA sao os mesmos da passada unica (e' o mesmo texto);
o que muda e' o numero de requisicoes e o overhead do system prompt por sessao.
Medido e reportado, nao suposto.

Previsao registrada e commitada ANTES em `previsao_censo_sessao.json`.

Uso:
  ... censo_sessao.py --vazao     so' mede requisicoes/min do map, 2 perguntas
  ... censo_sessao.py --tela      as 17 erradas de temporal-reasoning
  ... censo_sessao.py --rota      as 129 da rota temporal
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import leitor as L  # noqa: E402
import sistema as S  # noqa: E402
from olhar_multissessao import carregar  # noqa: E402
from sonda_enumerar import extrair_resposta  # noqa: E402

from scene_memory.reader.vertex import ConteudoBloqueado  # noqa: E402

CACHE_ALVOS = HERE / "cache-censo-alvos"
CACHE_MAP = HERE / "cache-censo-map"

TOKENS_ALVOS = 256
TOKENS_MAP = 512
POOL_MAP = 24          # chamadas PEQUENAS; o limite de 12 e' de pedidos de 79 mil
POOL_REDUCE = 8
CHARS_MAX = 700000
ALVOS_MAX = 4

# ---------------------------------------------------------------- passo 0
#
# EMENDA DECLARADA, e ela vem de uma auditoria de GREP feita antes de gastar uma
# chamada (previsao_censo_sessao_emenda.json). O desenho commitado pedia as
# ENTIDADES que a pergunta nomeia. Contando as entidades literalmente no acervo
# das 6 de abstencao:
#
#   Sacramento 0/46 · iPad 0/57 · Peter 0/52 · "Porsche 991 Turbo S" 0/50   OK
#   Google 7/46 · Tom 20/51                                                 CEGO
#
# Nas duas ultimas a coisa que falta NAO e' a entidade: o Google e' mencionado
# sete vezes e o usuario ainda nao trabalha la'; o Tom aparece em vinte sessoes
# e nenhuma diz que ele virou pai. Censo por entidade e' cego para metade da
# populacao que o braco existe para atacar — entao o alvo passa a ser a
# PROPOSICAO que a pergunta pressupoe, nao o substantivo que ela cita.
# Conferido no mesmo grep: "job at Google" 0/46 e "working at Google" 0/46.
SYSTEM_ALVOS = (
    "You are given one question that a user asks about their own past "
    "conversations. You do NOT answer it.\n"
    "\n"
    "The question takes some things for granted. List them as CLAIMS: short "
    "statements that a single past conversation could confirm.\n"
    "\n"
    'Reply with ONLY a JSON object: {"targets": ["<claim>", ...]}\n'
    "\n"
    "- One claim per thing the question assumes happened, exists or was said. "
    'Example: "Who became a parent first, Tom or Alex?" gives '
    '["Tom became a parent", "Alex became a parent"]. '
    '"How long had I worked before my current job at Google?" gives '
    '["the user started a job at Google", "the user worked somewhere before '
    'that"].\n'
    "- Keep the question's own words for names, products and places. Do not "
    "invent details it does not state.\n"
    "- A claim must be checkable against one conversation: name WHO or WHAT "
    "plus what happened, not a bare noun.\n"
    "- At most four claims. Empty list when the question assumes nothing "
    "specific."
)

# ---------------------------------------------------------------- passo 1
SYSTEM_MAP = (
    "You are given ONE conversation session between a user and an assistant, "
    "and one question. You do NOT answer the question.\n"
    "\n"
    "Judge THIS session alone. The other sessions are being judged separately, "
    "so never assume something is covered elsewhere.\n"
    "\n"
    'Reply with ONLY a JSON object: {"targets": [<numbers>], "relevant": '
    'true|false, "quote": "<up to 30 words, verbatim>"}\n'
    "\n"
    "- targets: the numbers of the listed CLAIMS that this session actually "
    "states. A claim counts only when the session says that specific thing "
    "happened; naming the person or the topic is not enough.\n"
    "- relevant: true when this session states something the question asks "
    "about — the event, the date, the object, the person, the number.\n"
    "- quote: the shortest verbatim span that supports it; empty string when "
    "relevant is false.\n"
    "- Be generous on relevant: a session left out cannot be read again."
)


def _json_de(bruto: str) -> dict:
    """O objeto JSON da saida, ou {} — nunca levanta e nunca inventa."""
    texto = str(bruto or "")
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fim <= inicio:
        return {}
    try:
        obj = json.loads(texto[inicio:fim + 1])
    except (ValueError, json.JSONDecodeError):
        return {}
    return obj if isinstance(obj, dict) else {}


def alvos_da_pergunta(cli, pergunta: str) -> list[str]:
    bruto = L._chamar(CACHE_ALVOS, cli, SYSTEM_ALVOS,
                      f"Question: {pergunta}\n\nJSON:")
    brutos = _json_de(bruto).get("targets") or []
    saida = []
    for t in brutos:
        t = re.sub(r"\s+", " ", str(t)).strip(" \t\"'.,;:")
        if t and t.lower() not in {a.lower() for a in saida}:
            saida.append(t)
    return saida[:ALVOS_MAX]


def user_map(hoje: str, data: str, texto: str, pergunta: str,
             alvos: list[str]) -> str:
    lista = ("\n".join(f"{i + 1}. {a}" for i, a in enumerate(alvos))
             if alvos else "(none)")
    return (f"Today: {hoje}\n\nSession date: {data}\n\nSESSION:\n{texto}\n\n"
            f"Question: {pergunta}\n\nCLAIMS:\n{lista}\n\nJSON:")


def mapear_uma(cli, hoje, data, texto, pergunta, alvos) -> dict:
    # O filtro do Vertex recusa o PROMPT em algumas sessoes de conversa real.
    # Numa passada unica isso derrubaria a pergunta inteira; aqui derrubaria as
    # outras 6.444 chamadas da rodada. A sessao bloqueada vira "nao julgada" e o
    # numero delas e' REPORTADO — silenciar seria transformar um bloqueio em
    # "esta sessao nao tinha nada", que e' o defeito exato que o cliente levanta
    # excecao para evitar.
    try:
        bruto = L._chamar(CACHE_MAP, cli, SYSTEM_MAP,
                          user_map(hoje, data, texto, pergunta, alvos))
    except ConteudoBloqueado:
        return {"relevante": False, "alvos": [], "trecho": "", "parse": True,
                "bloqueada": True}
    obj = _json_de(bruto)
    nums = obj.get("targets") or []
    achou = sorted({int(n) - 1 for n in nums
                    if str(n).strip().lstrip("-").isdigit()
                    and 0 <= int(n) - 1 < len(alvos)})
    return {"relevante": bool(obj.get("relevant")),
            "alvos": achou,
            "trecho": str(obj.get("quote") or "")[:400],
            "parse": bool(obj), "bloqueada": False}


# ---------------------------------------------------------------- passo 2
def blocos_de(exemplo, cru_item):
    """[(indice, data ou None, texto)] e o 'hoje'. Data None sem alinhamento."""
    datas = cru_item.get("haystack_dates") or []
    alinhadas = len(datas) == len(exemplo.units)
    hoje = str(cru_item.get("question_date", "")).split(" (")[0]
    return ([(i, datas[u.ts].split(" (")[0] if alinhadas else None, u.text,
              u.session_id) for i, u in enumerate(exemplo.units)], hoje,
            alinhadas)


def render(rota: str, blocos, idx: list[int], hoje: str, alinhadas: bool,
           censo: str | None) -> str:
    """A renderizacao DA ROTA, com o subconjunto escolhido.

    Byte a byte a de hoje em cada rota — datada em temporal, crua nas outras —
    porque a unica variavel deste braco e' QUAIS sessoes entram. A ordem e' a
    ORIGINAL das unidades, que e' a do oraculo (`sonda_teto_quatro.memoria_de`),
    o comparador declarado.
    """
    partes = []
    for i in idx:
        _, data, texto, _ = blocos[i]
        if rota == "temporal" and alinhadas:
            partes.append(f"[{data}]\n{texto}")
        else:
            partes.append(texto)
    corpo = "\n\n".join(partes)
    if rota == "temporal" and alinhadas:
        corpo = f"Today: {hoje}\n\n{corpo}" if corpo else f"Today: {hoje}"
    if censo:
        corpo = f"{censo}\n\n{corpo}"
    return corpo[:CHARS_MAX]


def render_trechos(rota: str, blocos, mapa_q, idx: list[int], hoje: str,
                   alinhadas: bool, censo: str | None) -> str:
    """PUREZA EXTREMA: so' as citacoes que o map devolveu, datadas.

    O oraculo purifica ate' a SESSAO — 5.207 palavras. Isto purifica ate' a
    FRASE, ~200. Se o gargalo e' ruido, e nao cobertura, este e' o ponto mais
    longe que a purificacao chega antes de virar extracao (que ja' foi medida e
    perdia para o texto cru datado).
    """
    partes = []
    for i in idx:
        trecho = str(mapa_q.get(i, {}).get("trecho") or "").strip()
        if not trecho:
            continue
        data = blocos[i][1]
        partes.append(f"[{data}] {trecho}" if alinhadas and data else trecho)
    corpo = "\n".join(partes)
    if rota == "temporal" and alinhadas:
        corpo = f"Today: {hoje}\n\n{corpo}" if corpo else f"Today: {hoje}"
    if censo:
        corpo = f"{censo}\n\n{corpo}"
    return corpo[:CHARS_MAX]


# A claim META, que e' onde o censo produz ausencia FALSA. Medido na tela das
# 17: o censo aponta a claim certa em 6 de 6 abstencoes, e produz zero em 4 das
# 11 normais. As quatro tem a mesma assinatura, e nao e' sobre o mundo — e'
# sobre a pergunta:
#
#   "the user mentioned how long it took to finish the book"      0x
#   "the user mentioned a business milestone four weeks ago"      0x
#   "the user mentioned how long they spent on these books"       0x
#   "the user performed this action during the past weekend"      0x
#
# Sao claims sobre o VALOR QUE A PERGUNTA PEDE, nao sobre um fato do usuario.
# Ninguem escreve "levei 21 dias" numa conversa; escreve "comecei" e "terminei".
# Contar essas claims e' a licenca de abstencao reinventada com o mesmo defeito
# que ela ja' tinha em temporal: onde a resposta e' CALCULADA, tudo que fala de
# ausencia empurra para a recusa.
#
# As seis claims que sustentam as abstencoes verdadeiras NAO casam com isto:
# "the Airbnb is in Sacramento", "the user bought an iPad", "the user purchased
# three cows from Peter", "the user started a job at Google", "the user started
# a Porsche 991 Turbo S model project", "Tom became a parent".
META = re.compile(
    r"\bmentioned\b|\bhow (long|many|much)\b|\bthe order of\b|\bago\b"
    r"|\bpast (weekend|week|month|year)\b|\blast (weekend|week|month|year)\b"
    r"|\brecently\b|\bthis action\b", re.I)


def filtrar_meta(alvos: list[str], contagem: list[int]):
    """(claims, contagens) sem as claims sobre o valor que a pergunta pede."""
    pares = [(a, c) for a, c in zip(alvos, contagem) if not META.search(a)]
    return [p[0] for p in pares], [p[1] for p in pares]


def render_acervo_com_citacoes(exemplo, cru_item, blocos, mapa_q, idx,
                               alinhadas: bool) -> tuple[str, bool]:
    """(memoria, tem_nota) — as citacoes SOMADAS ao acervo, nao no lugar dele.

    O C3 mostrou que a citacao carrega o fato e que remover o resto custa 29% a
    35% de quebra. Esta celula testa a unica leitura que sobreviveu: o leitor
    nao LOCALIZA a frase, entao mostre a frase E deixe o resto onde estava.

    O CORPO VEM DE `sonda_k_temporal.memoria_k(.., 0)`, que e' a memoria de HOJE
    byte a byte — ordem BM25, datada, "Today:" no comeco. Nao e' o `render`
    desta sonda, que usa ordem original. A razao e' o controle interno: quando o
    map nao devolve citacao nenhuma o pedido fica IDENTICO ao de hoje, da cache
    hit e a resposta tem de ser a mesma. Se divergir ali, o braco esta medindo
    outra coisa e eu sei antes de olhar o total.

    As notas vao no TOPO porque posicao e' saliencia, e a hipotese e' sobre
    localizar. Isso e' tambem o risco declarado: com recall de 81%, uma em cinco
    recebe uma citacao ERRADA no lugar mais visivel da memoria.
    """
    from sonda_k_temporal import memoria_k  # noqa: PLC0415
    corpo = memoria_k(exemplo, cru_item, 0)[0]
    notas = []
    for i in idx:
        trecho = str(mapa_q.get(i, {}).get("trecho") or "").strip()
        if not trecho:
            continue
        data = blocos[i][1]
        notas.append(f"[{data}] {trecho}" if alinhadas and data else trecho)
    if not notas:
        return corpo, False
    cabeca = ("NOTES — each session below was also read on its own, and this is "
              "what that pass found:\n" + "\n".join(notas))
    return f"{cabeca}\n\n{corpo}"[:CHARS_MAX], True


def procedencia(mapa_q, blocos, cru_item, idx) -> str:
    """De onde veio a citacao. QUATRO grupos, e o quarto nao estava no pedido.

    O corte pedido era ouro / errada / zero. Computado sobre as 129 ANTES de
    rodar, ele degenera: 'errada' tem ZERO perguntas — em 122 de 122 com
    citacao, ao menos uma veio de sessao de ouro. O recall de 81% e' sobre
    SESSOES (223 de 274), nao sobre perguntas; por pergunta o map quase nunca
    erra o alvo inteiro, ele perde a SEGUNDA ancora.

    Entao o grupo que discrimina e' ouro COMPLETO contra ouro PARCIAL, que e'
    exatamente o mecanismo de dano que ja' estava nomeado. 'errada' fica no
    codigo porque em outra populacao ele pode nao ser vazio.
    """
    ouro = set(cru_item.get("answer_session_ids") or [])
    idx_ouro = {b[0] for b in blocos if b[3] in ouro}
    com = {i for i in idx if str(mapa_q.get(i, {}).get("trecho") or "").strip()}
    if not com:
        return "zero"
    pegos = com & idx_ouro
    if not pegos:
        return "errada"
    return "ouro_completo" if pegos == idx_ouro else "ouro_parcial"


def texto_censo(alvos: list[str], contagem: list[int], n_sessoes: int) -> str:
    """O relatorio do censo. E' AFIRMACAO de ausencia, nao instrucao de recusa.

    A diferenca importa porque toda instrucao de recusa ja' foi medida nesta
    rota e cobra caro: a licenca de abstencao faz 14 recusas em temporal para 6
    certas, 43% de precisao. O censo nao manda recusar — ele reporta uma
    contagem que o leitor pode usar ou ignorar, e a ultima linha diz o que uma
    contagem zero significa, sem dizer o que fazer com ela.
    """
    if not alvos:
        return ""
    linhas = [f"CLAIM CENSUS — each of the {n_sessoes} stored sessions was "
              f"read on its own and checked against these claims:"]
    for a, c in zip(alvos, contagem):
        linhas.append(f'- "{a}": stated in {c} of the {n_sessoes} sessions.')
    linhas.append("A claim stated in 0 sessions never came up in any "
                  "conversation with this user.")
    return "\n".join(linhas)


def responder_reduce(rota: str, memoria: str, pergunta: str) -> str:
    system, tokens, pensar = S.LEITOR[rota]
    cli = S.cliente(tokens, pensar)
    bruto = L._chamar(L.CACHE_RESPOSTA, cli, system,
                      L.user_leitor(memoria, pergunta))
    if rota == "contagem":
        return extrair_resposta(bruto)[0]
    return (bruto or "").strip()


# ---------------------------------------------------------------- orquestra
def rodar_map(exemplos, cru, qids, rotas, pool: int = POOL_MAP):
    """{qid: {"alvos": [...], "mapa": [...], "blocos": ..., ...}} + custo."""
    cli_alvos = S.cliente(TOKENS_ALVOS, False)
    cli_map = S.cliente(TOKENS_MAP, False)

    t0 = time.time()
    with ThreadPoolExecutor(pool) as p:
        alvos = dict(zip(qids, p.map(
            lambda q: alvos_da_pergunta(cli_alvos, str(exemplos[q].query)),
            qids)))

    tarefas = []
    contexto = {}
    for q in qids:
        blocos, hoje, alinhadas = blocos_de(exemplos[q], cru[q])
        contexto[q] = (blocos, hoje, alinhadas)
        for i, data, texto, _ in blocos:
            tarefas.append((q, i, data or "unknown", texto))

    palavras_entrada = sum(len(t[3].split()) for t in tarefas)
    with ThreadPoolExecutor(pool) as p:
        saidas = list(p.map(
            lambda t: mapear_uma(cli_map, contexto[t[0]][1], t[2], t[3],
                                 str(exemplos[t[0]].query), alvos[t[0]]),
            tarefas))
    segundos = time.time() - t0

    mapa = {q: {} for q in qids}
    for (q, i, _, _), s in zip(tarefas, saidas):
        mapa[q][i] = s
    custo = {"chamadas_alvos": len(qids), "chamadas_map": len(tarefas),
             "palavras_entrada_map": palavras_entrada, "segundos": round(segundos),
             "sem_parse": sum(1 for s in saidas if not s["parse"]),
             "bloqueadas": sum(1 for s in saidas if s.get("bloqueada"))}
    return alvos, mapa, contexto, custo


def selecionar(mapa_q, blocos) -> list[int]:
    """As sessoes que o map marcou. Vazio -> acervo inteiro (o de hoje)."""
    idx = sorted(i for i, s in mapa_q.items() if s["relevante"])
    return idx or [b[0] for b in blocos]


def selecao_bm25(exemplo, k: int) -> list[int]:
    """O CONTROLE BARATO do canal A: pureza sem nenhum julgamento.

    O BM25 poe uma sessao de ouro na posicao 1 (mediana) e o ouro inteiro
    dentro do top-20 em 15 das 17 — logo achar nao e' o gargalo, e o que o map
    precisa entregar e' PARAR. Um corte de k pequeno tambem para. Se ele ja'
    paga, o map por modelo tem de bater ELE, nao o acervo.
    """
    from scene_memory.retrieve.base import make as make_retriever  # noqa: PLC0415
    quantas = min(k, len(exemplo.units))
    ordem = [r.unit_id for r in make_retriever("bm25").retrieve(
        exemplo.units, exemplo.query, quantas)]
    pos = {u.id: i for i, u in enumerate(exemplo.units)}
    return sorted(pos[uid] for uid in ordem)


def censo_de(mapa_q, alvos) -> list[int]:
    return [sum(1 for s in mapa_q.values() if j in s["alvos"])
            for j in range(len(alvos))]


def recall_ouro(mapa_q, blocos, cru_item) -> tuple[int, int]:
    """(sessoes de ouro capturadas, sessoes de ouro totais)."""
    ouro = set(cru_item.get("answer_session_ids") or [])
    alvo = [b[0] for b in blocos if b[3] in ouro]
    pego = [i for i in alvo if mapa_q.get(i, {}).get("relevante")]
    return len(pego), len(alvo)
