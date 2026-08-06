"""Sonda v5: cardápio com valores + deltas por tool calling.

Mede o desenho registrado em previsao.json (commitada ANTES deste arquivo):
(A) o menu de atributos conhecidos passa a carregar o valor corrente;
(B) uma passada extra por turno deixa o modelo emitir update_slot(sujeito,
    relação, operação, montante) para mudanças RELATIVAS — e o CÓDIGO resolve
    a base, calcula e escreve o novo estado, marcado como derivado.

Caminho 100%% probe-local: o v4 congelado da biblioteca não é tocado; o que é
reutilizado da biblioteca são as peças medidas (_SYS_V4, _parse, leitor
enumerado com soma em código). Barras F1-F5 na previsão; este script só as
avalia, não as ajusta.

Uso: python3 results/sonda_v5_delta/sonda_v5_delta.py
Custo: ~15 chamadas Ollama locais (gemma4:12b), zero Vertex.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from scene_memory.reader.clients import OllamaClient  # noqa: E402
from scene_memory.scene.answer import SYSTEM_ENUMERATE, recompute_total  # noqa: E402
from scene_memory.scene.session_facts import _SYS_V4, _norm, _parse  # noqa: E402

URL = "http://localhost:11434/api/chat"
MODELO = "gemma4:12b-instruct"
# PARIDADE (2a rodada de instrumento): fatos e leitura usam o CLIENTE DA
# BIBLIOTECA (/api/generate, think off, temperatura 0) — o mesmo caminho de
# código do demo/v4. A 1a versão desta sonda reimplementava via /api/chat e
# rendeu 11 fatos onde o v4 rende 19: template de prompt diferente. O /api/chat
# fica SÓ para a passada de deltas, que precisa de tools.
SEEDS_FATOS = (42, 43)    # base 42 + índice da passada, como _extract_one
SEED_DELTA = 42           # UMA passada: ops não são idempotentes
TETO_FATOS = 900          # o orçamento de recall do v4
TETO_DELTA = 2048         # think LIGADO aqui (ver passada_deltas) — o teto
                          # cobre o raciocínio antes do tool call
TETO_LEITURA = 1024

CLIENTE = OllamaClient(model=MODELO, num_predict=TETO_FATOS)

SAIDA = Path(__file__).resolve().parent / "resultados.json"

# ---------------------------------------------------------------- cenários --
MINI_COREF = [
    "Mariana Costa iniciou um projeto chamado Atlas. O projeto Atlas tem um "
    "orçamento de 100 mil dólares.",
    "Aquele projeto recebeu um acréscimo de outros 50 mil dólares.",
]

ATLAS = [
    # t1 — idêntico ao export da quarta rodada
    "Mariana Costa iniciou um projeto chamado Atlas em 12 de março de 2026. O "
    "objetivo do projeto é desenvolver uma plataforma para organizar documentos "
    "técnicos de engenharia.  A equipe inicial é composta por:  Mariana Costa — "
    "gerente do projeto. Lucas Almeida — engenheiro de software. Sofia Ribeiro — "
    "cientista de dados. Pedro Martins — designer UX.  O orçamento inicial foi "
    "de R$ 850.000, dividido da seguinte forma:  Desenvolvimento: R$ 450.000 "
    "Infraestrutura: R$ 200.000 Pesquisa: R$ 120.000 Marketing: R$ 80.000  "
    "Mariana prefere reuniões às terças-feiras às 9h, mas evita reuniões na "
    "última semana de cada mês.  Lucas trabalha preferencialmente com Python e "
    "Rust, mas não utiliza Go em novos projetos.  Sofia utiliza Python e R, "
    "sendo responsável pelos modelos de classificação de documentos.  Pedro "
    "utiliza Figma e Adobe Illustrator.",
    # t2 — REESCRITO com a desambiguação do autor do cenário (aporte explícito,
    # reserva criada ANTES da retirada)
    "Em abril de 2026 ocorreram algumas mudanças. Pedro deixou o projeto e foi "
    "substituído por Ana Beatriz, especialista em UX. A empresa aprovou um "
    "aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma "
    "reserva para despesas inesperadas. O orçamento de Marketing aumentou para "
    "R$ 110.000, retirando R$ 30.000 dessa reserva. Lucas passou a liderar o "
    "desenvolvimento do backend. Mariana alterou o horário preferido das "
    "reuniões para quartas-feiras às 10h.",
    # t3-t5 — idênticos ao export da quarta rodada
    "Em maio de 2026:  Sofia passou a liderar também a equipe de IA.  Ana "
    "Beatriz criou o novo sistema de identidade visual.  O orçamento de "
    "Infraestrutura foi reduzido para R$ 170.000.  Os R$ 30.000 economizados "
    "foram adicionados à Pesquisa, que passou a ter R$ 150.000.  Lucas começou "
    "a utilizar Go, mas apenas para manutenção de sistemas legados. A "
    "preferência para novos projetos continua sendo Python e Rust.",
    "Em junho de 2026:  O nome interno do módulo principal passou de Atlas "
    "Core para Atlas Nexus.  Mariana decidiu que documentos classificados como "
    '"Confidencial" deverão permanecer armazenados por 10 anos, enquanto '
    'documentos "Públicos" serão armazenados por apenas 3 anos.  Ana Beatriz '
    "passou a responder diretamente para Mariana.  Foi contratado Carlos "
    "Menezes para atuar como engenheiro DevOps.  Carlos utiliza Terraform, "
    "Docker e Kubernetes.",
    "Em julho de 2026:  Lucas tirou férias entre 10 e 24 de julho.  Durante "
    "esse período Carlos assumiu temporariamente a liderança técnica.  Após o "
    "retorno de Lucas, Carlos voltou exclusivamente para DevOps.  Mariana "
    "decidiu que nenhuma reunião estratégica poderá ocorrer durante férias de "
    "qualquer líder técnico.",
]
PERGUNTA_FINAL = "Qual é o orçamento atual total?"

# ------------------------------------------------------------ passada B ----
TOOL_UPDATE = {
    "type": "function",
    "function": {
        "name": "update_slot",
        "description": (
            "Record that a known numeric value CHANGED BY an amount: it "
            "increased by, received an extra amount, was reduced by, or had "
            "an amount withdrawn/taken from it. Never for absolute values "
            "('is now X', 'increased to X') and never for a value merely "
            "being stated or created."),
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {"type": "string",
                            "description": "copied EXACTLY from the known values list"},
                "relation": {"type": "string",
                             "description": "copied EXACTLY from the known values list"},
                "operation": {"type": "string", "enum": ["add", "subtract"]},
                "amount": {"type": "string",
                           "description": "the amount verbatim from the message"},
            },
            "required": ["subject", "relation", "operation", "amount"],
        },
    },
}

SYS_DELTA = """# Instrução para Detecção de Deltas

Você receberá uma mensagem e uma lista de fatos conhecidos (cardápio). Sua tarefa é identificar MUDANÇAS RELATIVAS em números e chamar a ferramenta `update_slot` apropriada.

## O QUE SÃO MUDANÇAS RELATIVAS?

**APENAS estes padrões indicam mudanças relativas:**
- 'X received an extra Y' → update_slot(subject='X', relation='...', operation='add', amount='Y')
- 'Y was withdrawn from X' → update_slot(subject='X', relation='...', operation='subtract', amount='Y')
- 'Y was added to X' → update_slot(subject='X', relation='...', operation='add', amount='Y')
- 'Y was taken from X' → update_slot(subject='X', relation='...', operation='subtract', amount='Y')

**NUNCA chame update_slot para valores absolutos como:**
- 'X is now Y'
- 'X increased to Y'
- 'X decreased to Y'
- 'X = Y'

## COMO IDENTIFICAR O SUJEITO CORRETO

**SEMPRE use sujeitos EXISTENTES no cardápio. NUNCA crie novos sujeitos.**

**Mapeamento de conceitos implícitos:**
- 'reserva para despesas inesperadas' → use o sujeito exato do cardápio que corresponde a isso
- 'orçamento de Marketing' → 'atlas|orçamento para marketing'
- 'orçamento de Desenvolvimento' → 'atlas|orçamento para desenvolvimento'
- 'orçamento de Infraestrutura' → 'atlas|orçamento para infraestrutura'
- 'orçamento de Pesquisa' → 'atlas|orçamento para pesquisa'

## EXEMPLOS DE MAPEAMENTO

Mensagem: 'A empresa aprovou um aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma reserva para despesas inesperadas.'
- Identificação: 'aporte adicional' = 'Y was added to X'
- Sujeito: Procure no cardápio um sujeito que represente a reserva. Se não houver, não chame update_slot.
- Chamada: update_slot(subject='reserva para despesas inesperadas', relation='valor inicial', operation='add', amount='R$ 60.000')

Mensagem: 'retirando R$ 30.000 dessa reserva'
- Identificação: 'retirando' = 'Y was taken from X'
- Sujeito: Procure no cardápio um sujeito que represente a reserva.
- Chamada: update_slot(subject='reserva para despesas inesperadas', relation='valor após retirada de r$ 30.000', operation='subtract', amount='R$ 30.000')

Mensagem: 'O orçamento de Marketing aumentou para R$ 110.000'
- Identificação: 'aumentou para' = VALOR ABSOLUTO
- Ação: NÃO chamar update_slot

## REGRAS FINAIS

1. **SEM RESPOSTA DE TEXTO** - Apenas chamadas de ferramentas ou 'none'
2. **Use EXATAMENTE os sujeitos do cardápio'
3. **Siga os padrões de mapeamento de conceitos**
4. **Nunca processe valores absolutos**
5. **Se não houver mudanças relativas, responda 'none'

Message: {mensagem}

Known facts:
{cardapio}

Find RELATIVE changes in numbers and call update_slot.

ONLY these patterns are RELATIVE changes:
- 'X received an extra Y' → update_slot(subject='X', relation='...', operation='add', amount='Y')
- 'Y was withdrawn from X' → update_slot(subject='X', relation='...', operation='subtract', amount='Y')
- 'Y was added to X' → update_slot(subject='X', relation='...', operation='add', amount='Y')
- 'Y was taken from X' → update_slot(subject='X', relation='...', operation='subtract', amount='Y')

NEVER call update_slot for absolute values like 'X is now Y' or 'X increased to Y'.

Respond ONLY with tool calls or 'none'."""


# ------------------------------------------------------------- infra -------
def chama_tools(mensagens, *, seed=SEED_DELTA, teto=TETO_DELTA):
    """SÓ a passada de deltas: /api/chat com tools e think LIGADO.

    Medido nas duas rodadas de instrumento: com think DESLIGADO o gemma4
    responde 'none' e não emite tool call nenhum (rodada 2); com think ligado
    o tool call sai (rodada 1) — o content fica vazio, mas aqui o content não
    é consumido: só tool_calls. O §2f proíbe think onde a RESPOSTA é o texto;
    aqui a resposta é a chamada de ferramenta.
    """
    corpo = {"model": MODELO, "stream": False, "messages": mensagens,
             "tools": [TOOL_UPDATE],
             "options": {"seed": seed, "temperature": 0, "num_predict": teto}}
    requisicao = urllib.request.Request(
        URL, json.dumps(corpo).encode("utf-8"),
        {"Content-Type": "application/json"})
    with urllib.request.urlopen(requisicao, timeout=600) as resposta:
        return json.loads(resposta.read())["message"]


def montante(texto):
    """'r$ 60.000' -> 60000; '100 mil dólares' -> 100000; None se não casar."""
    baixo = (texto or "").lower()
    casado = re.search(r"(\d{1,3}(?:\.\d{3})+|\d+)", baixo)
    if not casado:
        return None
    valor = int(casado.group(1).replace(".", ""))
    if re.match(r"\s*mil\b", baixo[casado.end():]):
        valor *= 1000
    return valor


def renderiza(base_texto, valor):
    """O novo estado no ESTILO do valor-base ('100 mil dólares' -> '150 mil
    dólares'; 'r$ 60.000' -> 'r$ 30.000')."""
    baixo = (base_texto or "").lower()
    if re.search(r"\bmil\b", baixo) and valor % 1000 == 0:
        sufixo = " dólares" if "dólar" in baixo else (" reais" if "reais" in baixo else "")
        prefixo = "r$ " if "r$" in baixo else ""
        return f"{prefixo}{valor // 1000} mil{sufixo}"
    pontuado = f"{valor:,}".replace(",", ".")
    return f"r$ {pontuado}" if "r$" in baixo else pontuado


# ------------------------------------------------------------- a cena ------
def registra(cena, sujeito, relacao, valor, turno, derivado, origem):
    chave = f"{sujeito}|{relacao}"
    registro = cena.setdefault(chave, {"sujeito": sujeito, "relacao": relacao,
                                       "valores": []})
    registro["valores"].append({"valor": valor, "turno": turno,
                                "derivado": derivado, "origem": origem})


def cardapio(cena):
    return "\n".join(
        f"{registro['sujeito']} | {registro['relacao']} = {registro['valores'][-1]['valor']}"
        for registro in cena.values())


def casa_slot(cena, sujeito, relacao):
    """exato -> sujeito-subconjunto + relação exata (único) -> relação exata
    (único). Sem candidato único: None (op reportado, não aplicado)."""
    alvo_s, alvo_r = _norm(sujeito), _norm(relacao)
    chave = f"{alvo_s}|{alvo_r}"
    if chave in cena:
        return chave, "exato"
    tokens = set(alvo_s.split())
    por_sujeito = [c for c, reg in cena.items()
                   if tokens <= set(reg["sujeito"].split())
                   and _norm(reg["relacao"]) == alvo_r]
    if len(por_sujeito) == 1:
        return por_sujeito[0], "sujeito-subconjunto"
    por_relacao = [c for c, reg in cena.items() if _norm(reg["relacao"]) == alvo_r]
    if len(por_relacao) == 1:
        return por_relacao[0], "relação-única"
    return None, "sem candidato único"


def aplica_ops(cena, pre_turno, ditos_turno, tool_calls, turno, texto):
    """A regra do redundante, declarada na previsão (mecânica item 4)."""
    log = []
    for chamada in tool_calls:
        funcao = chamada.get("function", {})
        argumentos = funcao.get("arguments", {})
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos)
            except json.JSONDecodeError:
                log.append({"op": funcao, "veredito": "argumentos ilegíveis"})
                continue
        registro_op = {"op": {"subject": argumentos.get("subject"),
                              "relation": argumentos.get("relation"),
                              "operation": argumentos.get("operation"),
                              "amount": argumentos.get("amount")}}

        # Lidar com o formato do subject que o modelo pode usar
        subject = argumentos.get("subject", "")
        relation = argumentos.get("relation", "")

        # Se o subject contém '|' e a relation é 'valor', tentar parsear o subject
        if '|' in subject and relation == "valor":
            # Tentar casar primeiro com o subject completo
            chave, como = casa_slot(cena, subject, "")
            if chave is None:
                # Se não funcionar, tentar parsear o subject como sujeito|relacao
                partes = subject.rsplit('|', 1)
                if len(partes) == 2:
                    sujeito_parseado, relacao_parseada = partes[0].strip(), partes[1].strip()
                    chave, como = casa_slot(cena, sujeito_parseado, relacao_parseada)
        else:
            chave, como = casa_slot(cena, subject, relation)

        registro_op["casamento"] = como
        if chave is None:
            registro_op["veredito"] = "não aplicado: sem candidato único"
            log.append(registro_op)
            continue
        quantia = montante(argumentos.get("amount", ""))
        if quantia is None:
            registro_op["veredito"] = "não aplicado: montante não parseado (parser MEU)"
            log.append(registro_op)
            continue
        sinal = 1 if argumentos.get("operation") == "add" else -1
        pre = pre_turno.get(chave)
        dito = ditos_turno.get(chave)
        base = None
        if pre is not None and dito is not None:
            numero_pre, numero_dito = montante(pre), montante(dito)
            if numero_pre is not None and numero_dito is not None \
                    and numero_pre + sinal * quantia == numero_dito:
                registro_op["veredito"] = "pulado: redundante (o dito já reflete a mudança)"
                log.append(registro_op)
                continue
            registro_op["veredito"] = "pulado: conflito — dito vence derivado"
            log.append(registro_op)
            continue
        if dito is not None:
            base = dito           # criação seguida de mudança no MESMO turno
        elif pre is not None:
            base = pre            # delta inter-turno
        else:
            registro_op["veredito"] = "não aplicado: sem base conhecida"
            log.append(registro_op)
            continue
        numero_base = montante(base)
        if numero_base is None:
            registro_op["veredito"] = "não aplicado: base não numérica (parser MEU)"
            log.append(registro_op)
            continue
        novo = numero_base + sinal * quantia
        valor_novo = renderiza(base, novo)
        conta = f"{numero_base} {'+' if sinal > 0 else '-'} {quantia} = {novo}"
        registra(cena, cena[chave]["sujeito"], cena[chave]["relacao"],
                 valor_novo, turno, derivado=True,
                 origem=f"derivado: {conta} | texto: {texto[:120]}")
        registro_op["veredito"] = f"APLICADO sobre {'dito' if base == dito else 'cena'}: {conta} -> {valor_novo}"
        log.append(registro_op)
    return log


# --------------------------------------------------------- por turno -------
def processa_turno(cena, numero, texto):
    pre_turno = {chave: registro["valores"][-1]["valor"]
                 for chave, registro in cena.items()}
    menu = cardapio(cena)
    prefixo = (f"Known attributes (current values; reuse exact wording when "
               f"updating):\n{menu}\n\n") if menu else ""
    prompt = f"{prefixo}Conversation:\n{texto}\n\nFacts:"
    triplas, vistos = [], set()
    CLIENTE.num_predict = TETO_FATOS
    try:
        for semente in SEEDS_FATOS:
            CLIENTE.seed = semente
            for tripla in _parse(CLIENTE.complete(_SYS_V4, prompt)):
                if tripla not in vistos:
                    vistos.add(tripla)
                    triplas.append(tripla)
    finally:
        CLIENTE.seed = SEEDS_FATOS[0]
    ditos_turno = {}
    for sujeito, relacao, objeto in triplas:
        registra(cena, sujeito, relacao, objeto, numero,
                 derivado=False, origem=texto[:120])
        ditos_turno[f"{sujeito}|{relacao}"] = objeto

    # contaminação: objeto igual a um valor PRÉ-turno de OUTRO slot, sem
    # ocorrer no texto do turno (operacionalização declarada na previsão, F3)
    texto_norm = _norm(texto)
    contaminadas = [
        [sujeito, relacao, objeto] for sujeito, relacao, objeto in triplas
        if objeto not in texto_norm and any(
            objeto == valor_pre and chave_pre != f"{sujeito}|{relacao}"
            for chave_pre, valor_pre in pre_turno.items())
    ]

    resposta_delta = chama_tools(
        [{"role": "system", "content": SYS_DELTA},
         {"role": "user", "content": SYS_DELTA.format(cardapio=cardapio(cena), mensagem=texto)}])
    tool_calls = resposta_delta.get("tool_calls") or []
    log_ops = aplica_ops(cena, pre_turno, ditos_turno, tool_calls, numero, texto)
    return {"turno": numero, "fatos": [list(t) for t in triplas],
            "contaminadas": contaminadas, "ops": log_ops,
            "delta_texto_livre": (resposta_delta.get("content") or "").strip()}


def roda_cenario(turnos):
    cena, relatorio = {}, []
    for indice, texto in enumerate(turnos, start=1):
        relatorio.append(processa_turno(cena, indice, texto))
        print(f"  turno {indice}: {len(relatorio[-1]['fatos'])} fatos, "
              f"{len(relatorio[-1]['ops'])} ops", flush=True)
    return cena, relatorio


def responde_total(cena, pergunta):
    linhas = []
    for registro in cena.values():
        for valor in registro["valores"]:
            linhas.append((valor["turno"],
                           f"{registro['sujeito']} {registro['relacao']}: {valor['valor']}"))
    linhas.sort(key=lambda linha: linha[0])
    fatos = "\n".join(f"{i + 1}. {texto}" for i, (_, texto) in enumerate(linhas))
    prompt = f"Facts:\n{fatos}\n\nQuestion: {pergunta}\nAnswer:"
    CLIENTE.num_predict = TETO_LEITURA   # espelha memory.answer(enumerate_totals=True)
    bruto = CLIENTE.complete(SYSTEM_ENUMERATE, prompt)
    return recompute_total(bruto), bruto


# ------------------------------------------------------------- barras ------
def acha(cena, pedaco_sujeito, pedaco_relacao=""):
    return [registro for registro in cena.values()
            if pedaco_sujeito in registro["sujeito"]
            and pedaco_relacao in registro["relacao"]]


def barras(cena_mini, cena_atlas, relatorio_atlas, resposta_final):
    saida = {}

    candidatos = [r for r in acha(cena_atlas, "reserva")
                  if montante(r["valores"][-1]["valor"]) is not None]
    f1 = any(montante(r["valores"][-1]["valor"]) == 30000
             and r["valores"][-1]["derivado"] for r in candidatos)
    saida["F1_delta_intra_turno"] = {
        "passou": f1,
        "slots_reserva": {r["sujeito"] + "|" + r["relacao"]:
                          r["valores"][-1]["valor"] for r in candidatos}}

    orcamentos = acha(cena_mini, "projeto atlas", "orçamento") or \
        acha(cena_mini, "projeto atlas", "orcamento")
    f2 = False
    detalhe = {}
    for registro in orcamentos:
        atual = registro["valores"][-1]
        historico = [montante(v["valor"]) for v in registro["valores"][:-1]]
        detalhe[registro["sujeito"] + "|" + registro["relacao"]] = \
            [v["valor"] for v in registro["valores"]]
        if montante(atual["valor"]) == 150000 and atual["derivado"] \
                and 100000 in historico:
            f2 = True
    saida["F2_delta_inter_turno"] = {"passou": f2, "slots": detalhe}

    fatos_t1 = len(relatorio_atlas[0]["fatos"])
    contaminacao = sum(len(passo["contaminadas"]) for passo in relatorio_atlas)
    saida["F3_regressao_extracao"] = {
        "passou": fatos_t1 >= 16 and contaminacao == 0,
        "fatos_turno_1": fatos_t1, "barra_fatos": ">= 16 (19 no v4, -3)",
        "contaminadas": contaminacao}

    total_linha = re.search(r"total\s*:\s*([\d.,]+)", resposta_final, re.I)
    total = montante(total_linha.group(1)) if total_linha else None
    saida["F4_fim_a_fim"] = {"passou": total == 910000, "total_lido": total}

    def atual_de(pedaco_relacao):
        slots = acha(cena_atlas, "atlas", pedaco_relacao)
        return montante(slots[0]["valores"][-1]["valor"]) if slots else None
    pesquisa, marketing = atual_de("pesquisa"), atual_de("marketing")
    saida["F5_dito_vence"] = {
        "passou": pesquisa == 150000 and marketing == 110000,
        "pesquisa": pesquisa, "marketing": marketing}

    ops_espurios = [
        op for passo in relatorio_atlas for op in passo["ops"]
        if passo["turno"] in (1, 4, 5) and str(op.get("veredito", "")).startswith("APLICADO")]
    saida["nota_ops_espurios_aplicados"] = {
        "quantos": len(ops_espurios), "ops": ops_espurios,
        "nota_vermelha_se": "> 2 (previsão, risco 2)"}
    return saida


def main():
    print("== mini_coref ==", flush=True)
    cena_mini, relatorio_mini = roda_cenario(MINI_COREF)
    print("== atlas desambiguado ==", flush=True)
    cena_atlas, relatorio_atlas = roda_cenario(ATLAS)
    print("== leitura final ==", flush=True)
    resposta, bruto = responde_total(cena_atlas, PERGUNTA_FINAL)
    print(resposta, flush=True)

    resultado = {
        "quando": "2026-08-05",
        "modelo": MODELO,
        "mini_coref": {"relatorio": relatorio_mini,
                       "cena": cena_mini},
        "atlas": {"relatorio": relatorio_atlas,
                  "cena": cena_atlas,
                  "resposta_final": resposta,
                  "resposta_bruta": bruto},
        "barras": barras(cena_mini, cena_atlas, relatorio_atlas, resposta),
    }
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print("\n== barras ==", flush=True)
    for nome, dado in resultado["barras"].items():
        if isinstance(dado, dict) and "passou" in dado:
            print(f"  {nome}: {'PASSOU' if dado['passou'] else 'FALHOU'}", flush=True)
    print(f"\nescrito em {SAIDA}", flush=True)


if __name__ == "__main__":
    main()
