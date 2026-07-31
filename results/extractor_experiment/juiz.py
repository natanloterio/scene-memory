#!/usr/bin/env python3
"""Juiz LLM para a sobrevivencia do gold — medida ADICIONAL, nao substituta.

Por que existe: `substring_match_relaxed` exige a frase contigua do gold e
recusa respostas corretas. Medido em 2026-07-31 nas 44 nao enviesadas do arm
gemini-3-flash: das 12 falhas, SEIS tinham o nucleo da resposta no texto e na
cena (GR-90, Sugar Factory, Pilsner, 1:10, Patagonia, blue scaly) e o matcher
recusou todas. A diferenca entre os arms medidos e' de UMA pergunta; o erro do
medidor e' SEIS. O experimento estava discriminando dentro do ruido do proprio
instrumento.

O que este script NAO faz: mexer no `substring_match_relaxed`. Ele acrescenta
uma coluna. Todo numero ja publicado continua reproduzivel, e os dois criterios
ficam lado a lado — se discordarem muito, isso e' informacao, nao um problema a
esconder.

VIES DE AUTO-JULGAMENTO: julgar a cena do gemini-3-flash com o proprio
gemini-3-flash favorece esse arm. Por isso o juiz e' UM SO' para todos os arms e
o script mede a concordancia do juiz com casos de resposta conhecida antes de
qualquer numero ser usado (`--validar`). Um juiz que nao passa na validacao nao
tem seu veredito reportado.

Uso:
  P=/home/loterio/anaconda3/bin/python3
  $P results/extractor_experiment/juiz.py --validar
  $P results/extractor_experiment/juiz.py --arm=vertex_gemini-3-flash-preview
"""
from __future__ import annotations


import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from extract_qwen import Extracted, render  # noqa: E402
from scene_memory import datasets  # noqa: E402
from scene_memory.eval.e2e import substring_match_relaxed as match  # noqa: E402
from scene_memory.reader.clients import (  # noqa: E402
    make_client, request_fingerprint, set_token_budget)
import scene_memory.reader.vertex  # noqa: E402,F401  registra o esquema

MODELO_JUIZ = "vertex:gemini-3-flash-preview"
CACHE = HERE / "cache-juiz2"   # esquema novo de chave; o antigo fica orfao
WORKERS = 24

SYSTEM = (
    "You decide whether a memory scene CONTAINS the content of a given answer. "
    "Reply with ONLY a JSON object: "
    '{"suficiente": true|false, "trecho": "<the exact line from the scene that '
    'carries it, or empty>"}\n'
    "\n"
    "`trecho` must be COPIED character for character from the scene, in the "
    "scene's own language. Do not translate it, do not rephrase it, do not fix "
    "its grammar. A `trecho` that does not appear literally in the scene "
    "invalidates the whole verdict — measured: a citation was returned as "
    "\"Veja produz:\" when the scene said \"Veja produces:\", and a citation was "
    "invented outright for a fact the conversation never contained.\n"
    "\n"
    "The QUESTION is context: it tells you what kind of thing is being asked. "
    "It is NOT a checklist. Do NOT require the scene to confirm every "
    "descriptive detail the question mentions. If the question asks for 'that "
    "dessert shop with the giant milkshakes' and the scene names the shop and "
    "its location, that is TRUE even when the scene never mentions milkshakes.\n"
    "\n"
    "Rules:\n"
    "- TRUE when the scene carries the gold answer's key content — the names, "
    "values, numbers it asserts. Wording may differ.\n"
    "- When the gold answer lists SEVERAL items, the scene must carry ALL of "
    "them. One of four is FALSE.\n"
    "- FALSE when the scene only mentions the topic without the specific value "
    "the gold answer asserts.\n"
    "- Do NOT use outside knowledge. Not in the scene means FALSE, even when "
    "you happen to know the answer.\n"
    "- Judge CONTENT PRESENCE, not whether a reader could pick this answer out "
    "of several candidates in the scene. Other plausible entries nearby do not "
    "make it FALSE."
)


def _cliente_local(local: threading.local):
    if not hasattr(local, "c"):
        # 2048, nao 512: o veredito cabe em ~40 tokens, mas o modelo as vezes
        # gasta centenas PENSANDO mesmo com thinkingBudget=0 — medido numa cena
        # do corpus completo (490 tokens de pensamento, finishReason=STOP, zero
        # texto). O payload manda budget 0 e e' honrado na maioria das chamadas;
        # a folga existe para o resto, porque discutir com o modelo nao e' opcao
        # e a alternativa e' a run inteira morrer numa cena.
        local.c = set_token_budget(make_client(MODELO_JUIZ), 2048)
    return local.c


def julgar(pergunta: str, gold: str, cena: str, cliente) -> dict:
    # A PERGUNTA entra no julgamento e na chave. Sem ela o juiz nao decide:
    # em a40e080f a cena cita Patagonia e Southwest Airlines, e se as duas
    # empresas RESPONDEM depende do que foi perguntado. A primeira versao
    # omitia a pergunta e reprovou esse caso por falta de contexto, nao por
    # falta de informacao na cena.
    # A chave vem da impressao digital do PEDIDO REAL. A versao anterior listava
    # os componentes a mao e o texto da instrucao ficou de fora — quando eu
    # reescrevi o prompt no meio da sessao, vereditos das duas versoes passaram a
    # conviver sob a mesma chave e TODO numero publicado virou mistura. Foi o
    # quinto caso da mesma familia no mesmo dia, e o primeiro dentro da propria
    # ferramenta construida para conferir os outros.
    entrada_para_chave = (f"QUESTION:\n{pergunta}\n\nSCENE:\n{cena}\n\n"
                          f"GOLD ANSWER:\n{gold}\n\nJSON:")
    chave = request_fingerprint(cliente, SYSTEM, entrada_para_chave)
    caminho = CACHE / f"{chave}.json"
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))
    entrada = entrada_para_chave
    # Em algumas cenas o modelo gasta o orcamento PENSANDO apesar de
    # thinkingBudget=0 e devolve texto vazio com finishReason=STOP. Medido:
    # com teto 512 pensou 490; com 2048 pensou 1965. Ele consome o que houver,
    # entao aumentar o teto nao conserta — so' da mais espaco para pensar.
    # Uma segunda tentativa com semente diferente costuma sair do buraco; se
    # nao sair, o juiz SE ABSTEM. Abstencao e' contada a parte e nunca vira
    # "insuficiente": converter falha de infraestrutura em veredito negativo
    # rebaixaria em silencio o arm que por acaso tem a cena problematica.
    resposta = None
    for tentativa in range(2):
        try:
            if tentativa:
                cliente.seed = (cliente.seed or 0) + 1
            resposta = cliente.complete(SYSTEM, entrada)
            break
        except RuntimeError as err:
            if "VAZIO" not in str(err) or tentativa:
                if "VAZIO" not in str(err):
                    raise
                veredito = {"suficiente": None, "trecho": "",
                            "erro": f"abstencao: {str(err)[:120]}"}
                CACHE.mkdir(exist_ok=True)
                caminho.write_text(json.dumps(veredito, ensure_ascii=False),
                                   encoding="utf-8")
                return veredito
    inicio, fim = resposta.find("{"), resposta.rfind("}")
    try:
        veredito = json.loads(resposta[inicio:fim + 1])
        suficiente = bool(veredito.get("suficiente"))
        trecho = str(veredito.get("trecho", ""))[:200]
        # O JUIZ TAMBEM PRECISA DE ATERRAMENTO. Medido em 2026-07-31: em
        # b759caee ele respondeu "sim" citando o trecho
        # "Jessica Poole (@jessica_poole_jewellery): ..." que NAO EXISTE na
        # conversa — inventou a evidencia. E' a mesma exigencia que o extrator
        # ja faz de si mesmo (a citacao tem de estar literal na fonte), aplicada
        # a ferramenta que confere o extrator. Sem isto o teto medido inclui
        # vereditos fabricados.
        #
        # A comparacao ignora espacos em branco: o juiz reformata quebra de
        # linha o tempo todo e isso nao e' invencao.
        if suficiente and trecho:
            # POR PEDACO, nao pela string inteira. O juiz junta duas linhas da
            # cena numa citacao so' separando com ';' — comportamento legitimo
            # que a comparacao literal rejeitava. Uma citacao INVENTADA tem
            # pedacos que nao aparecem em lugar nenhum, entao exigir cada pedaco
            # mantem a deteccao e para de punir a juncao.
            achatar = lambda s: " ".join(s.split()).lower()  # noqa: E731
            cena_lisa = achatar(cena)
            pedacos = [x for x in re.split(r"[;\n]", trecho)
                       if len(x.split()) >= 4]        # fragmento curto nao prova nada
            if not pedacos:
                pedacos = [trecho]
            if not all(achatar(p) in cena_lisa for p in pedacos):
                veredito = {"suficiente": None, "trecho": trecho,
                            "erro": "abstencao: o trecho citado nao existe na cena"}
                CACHE.mkdir(exist_ok=True)
                caminho.write_text(json.dumps(veredito, ensure_ascii=False),
                                   encoding="utf-8")
                return veredito
        veredito = {"suficiente": suficiente, "trecho": trecho}
    except (ValueError, json.JSONDecodeError):
        # Nao inventa um veredito: um juiz ilegivel vira abstencao explicita, que
        # o chamador conta separado em vez de somar como "nao".
        veredito = {"suficiente": None, "trecho": "", "erro": resposta[:200]}
    CACHE.mkdir(exist_ok=True)
    caminho.write_text(json.dumps(veredito, ensure_ascii=False), encoding="utf-8")
    return veredito


def cenas_do_arm(arm: str, num_predict: int = 32768,
                think: bool = False) -> dict[str, str]:
    """Reconstroi a cena por pergunta a partir do cache de extracao.

    A configuracao e' DECLARADA, nao lida do nome do arquivo. A versao anterior
    escolhia o maior `np` presente no diretorio — heuristica que quebrou assim
    que o nome passou a ser a impressao digital do pedido, e que ja era fragil:
    "o maior orcamento no diretorio" nao e' a mesma coisa que "o orcamento desta
    medicao".
    """
    from cache_paths import caminho, cliente_de
    # NOME EXPLICITO: `SYSTEM` neste modulo e' a instrucao do JUIZ. Usa-la
    # aqui calcula a impressao digital com o prompt errado e nenhum arquivo
    # bate. Falhou ruidoso (zero cenas) em vez de ler dados de outra
    # configuracao em silencio — que era o modo de falha do esquema antigo.
    from extract_qwen import SYSTEM as SYSTEM_EXTRATOR, build_user
    from scene_memory import datasets
    from scene_memory.retrieve.base import make as make_retriever

    diretorio = next(HERE.glob(f"cache-*{arm}"), None)
    if diretorio is None:
        raise SystemExit(f"nenhum cache-*{arm} encontrado")
    modelo = ("vertex:" + arm.split("vertex_")[-1] if arm.startswith("vertex_")
              else "ollama:" + arm.split("ollama_")[-1].replace("_", ":", 1))
    cli = cliente_de(modelo, num_predict, think)
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    retriever = make_retriever("bm25")

    por_pergunta: dict[str, list[Extracted]] = {}
    for qid, exemplo in exemplos.items():
        por_id = {u.id: u for u in exemplo.units}
        top = [por_id[r.unit_id]
               for r in retriever.retrieve(exemplo.units, exemplo.query, 5)]
        fatos: list[Extracted] = []
        for unidade in top:
            arquivo = caminho(diretorio, qid, unidade, cli, SYSTEM_EXTRATOR, build_user)
            if not arquivo.exists():
                fatos = None
                break
            fatos.extend(
                Extracted(**{**f, "qualifiers": tuple(tuple(q) for q in f["qualifiers"])})
                for f in json.loads(arquivo.read_text(encoding="utf-8"))["facts"])
        if fatos is not None:
            por_pergunta[qid] = render(fatos)
    return por_pergunta


def _em_paralelo(itens, funcao):
    local = threading.local()
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda i: funcao(i, _cliente_local(local)), itens))


def validar() -> bool:
    """O juiz concorda onde a resposta ja e' conhecida?

    Dois grupos com verdade estabelecida a mao nesta sessao:
      - as 6 em que o nucleo da resposta esta na cena e o matcher recusou
        (o juiz DEVE dizer suficiente=true);
      - as 2 em que o nucleo nao esta em lugar nenhum do texto
        (o juiz DEVE dizer suficiente=false).
    Mais uma amostra das que o matcher ACEITA, onde ele quase nao erra para o
    lado positivo — o juiz deve concordar.
    """
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cenas = cenas_do_arm("vertex_gemini-3-flash-preview")
    deve_sim = ["488d3006", "e9327a54", "89527b6b", "65240037", "16c90bf4", "a40e080f"]
    # FALSOS POSITIVOS do matcher, adjudicados a mao em 2026-07-31. Ele aceita
    # porque parte o gold em ',' e 'or' e casa UM fragmento:
    #   6ae235be pede 4 processos de refino, a cena tem 1 ("Atmospheric
    #            distillation") — o matcher aceita;
    #   cc539528 pede "Ruby, Python or PHP", casou a palavra "Python" solta.
    # A primeira versao desta validacao usava a saida do matcher como verdade e
    # teria REPROVADO o juiz por acertar. Verdade de validacao nao pode vir do
    # instrumento sob suspeita.
    falso_positivo = ["6ae235be", "cc539528"]
    deve_nao = ["b759caee", "6222b6eb"] + falso_positivo
    aceitas = [q for q, c in cenas.items()
               if q in exemplos and q not in falso_positivo
               and match(c, str(exemplos[q].gold_answer))][:12]

    casos = ([(q, True) for q in deve_sim] + [(q, False) for q in deve_nao]
             + [(q, True) for q in aceitas])
    vereditos = _em_paralelo(
        casos, lambda caso, cli: julgar(str(exemplos[caso[0]].query),
                                 str(exemplos[caso[0]].gold_answer),
                                 cenas[caso[0]], cli))

    acertos = falhas = abstencoes = 0
    print(f"{'id':<11}{'esperado':>10}{'juiz':>8}   trecho")
    for (qid, esperado), v in zip(casos, vereditos):
        obtido = v["suficiente"]
        if obtido is None:
            abstencoes += 1
            marca = "ABSTEVE"
        elif obtido == esperado:
            acertos += 1
            marca = "ok"
        else:
            falhas += 1
            marca = "DISCORDA"
        print(f"{qid:<11}{str(esperado):>10}{str(obtido):>8}   {marca}: "
              f"{v.get('trecho','')[:60]}")
    total = len(casos)
    print(f"\nconcordancia: {acertos}/{total}  discordancias: {falhas}  "
          f"abstencoes: {abstencoes}")
    # Criterio em DUAS faixas, porque "reprovado" seria a leitura errada de um
    # juiz que erra sempre para o mesmo lado.
    #
    # Medido em 2026-07-31, apos tres iteracoes de prompt: 20/22, com as MESMAS
    # duas discordancias resistindo a todas elas (e9327a54, c4f10528). As duas
    # sao "me lembre o nome daquele X" com varios candidatos parecidos na cena,
    # e nas duas o juiz recusa uma cena que CONTEM a resposta. O vies e'
    # direcional: ele so' erra recusando.
    #
    # Um juiz assim nao da a verdade, da um PISO. E um piso com vies conhecido
    # vale mais que o substring_match_relaxed, que erra nos DOIS sentidos
    # (recusa 6 de 44 corretas, e aceita gold de 4 itens com 1 item na cena).
    #
    # Parei de iterar de proposito: 22 casos com verdade fixada por mim nao
    # sustentam mais ajuste sem virar overfit ao meu proprio julgamento.
    so_recusa = all(esperado is True
                    for (qid, esperado), v in zip(casos, vereditos)
                    if v["suficiente"] is not None and v["suficiente"] != esperado)
    if abstencoes == 0 and falhas == 0:
        print("JUIZ APROVADO — concorda em todos os casos de verdade conhecida")
        return True
    if abstencoes == 0 and so_recusa and acertos / total >= 0.85:
        print(f"JUIZ APROVADO COMO PISO — {acertos}/{total}, e TODAS as "
              f"discordancias sao recusas indevidas.\n"
              f"  Os numeros dele SUBESTIMAM o arm. Reporte como limite "
              f"inferior, nunca como acuracia.")
        return True
    print(f"JUIZ REPROVADO — {acertos}/{total}, {abstencoes} abstencoes, "
          f"discordancias nos dois sentidos: nao ha como corrigir a leitura.")
    return False


def aplicar(arm: str) -> None:
    exemplos = {e.id: e for e in datasets.load("lme_heldout_s")}
    cenas = {q: c for q, c in cenas_do_arm(arm).items() if q in exemplos}
    alvo = set(json.loads((HERE / "prediction.json").read_text(
        encoding="utf-8"))["baseline_12_alvo"]["ids_que_perdem"])
    ids = sorted(cenas)
    vereditos = _em_paralelo(
        ids, lambda q, cli: julgar(str(exemplos[q].query),
                                   str(exemplos[q].gold_answer), cenas[q], cli))

    for nome, conjunto in [("todas", set(ids)), ("44 nao enviesadas",
                                                 set(ids) - alvo)]:
        sub = [(q, v) for q, v in zip(ids, vereditos) if q in conjunto]
        lex = sum(match(cenas[q], str(exemplos[q].gold_answer)) for q, _ in sub)
        juiz = sum(1 for _, v in sub if v["suficiente"] is True)
        vira = [q for q, v in sub
                if v["suficiente"] and not match(cenas[q], str(exemplos[q].gold_answer))]
        perde = [q for q, v in sub
                 if v["suficiente"] is False and match(cenas[q], str(exemplos[q].gold_answer))]
        print(f"\n{arm} — {nome} (n={len(sub)})")
        print(f"  substring_match_relaxed: {lex}/{len(sub)}")
        print(f"  juiz LLM:                {juiz}/{len(sub)}")
        print(f"  o juiz aceita e o matcher nao: {len(vira)} {vira[:8]}")
        print(f"  o matcher aceita e o juiz nao: {len(perde)} {perde[:8]}")


if __name__ == "__main__":
    if "--validar" in sys.argv[1:]:
        raise SystemExit(0 if validar() else 1)
    arm = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--arm=")), None)
    if not arm:
        raise SystemExit("use --validar ou --arm=<sufixo do cache>")
    aplicar(arm)
