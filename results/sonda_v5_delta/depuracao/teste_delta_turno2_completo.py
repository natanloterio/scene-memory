#!/usr/bin/env python3
"""
Script de teste completo para verificar a emissão de tool_calls pelo gemma4:12b
para operações delta no turno 2 do cenário Atlas, incluindo o cardápio.
"""

import json
import urllib.request
from pathlib import Path

# --- Configurações ---
URL = "http://localhost:11434/api/chat"
MODELO = "gemma4:12b"

# --- Definição da Tool ---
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

# --- Dados de Teste ---

# Texto do turno 2 do cenário Atlas
TURNO_2_TEXTO = """Em abril de 2026 ocorreram algumas mudanças. Pedro deixou o projeto e foi substituído por Ana Beatriz, especialista em UX. A empresa aprovou um aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma reserva para despesas inesperadas. O orçamento de Marketing aumentou para R$ 110.000, retirando R$ 30.000 dessa reserva. Lucas passou a liderar o desenvolvimento do backend. Mariana alterou o horário preferido das reuniões para quartas-feiras às 10h."""

# Cardápio simulando o estado após o turno 1
# Este é um subconjunto relevante do cardápio real que seria gerado.
TURNO_1_CARDAPIO = """atlas | orçamento para marketing = r$ 80.000
atlas | orçamento para desenvolvimento = r$ 450.000
atlas | orçamento para infraestrutura = r$ 200.000
atlas | orçamento para pesquisa = r$ 120.000
reserva para despesas inesperadas | valor inicial = r$ 0"""

# Instrução específica (conteúdo do sys-delta-turno-2-especifica-sem-exemplos-raw.md)
SYS_DELTA_ESPECIFICA = """# Instrução Específica para Detecção de Deltas no Turno 2 do Cenário Atlas (Sem Exemplos Raw)

## MENSAGEM A ANALISAR

```
Em abril de 2026 ocorreram algumas mudanças. Pedro deixou o projeto e foi substituído por Ana Beatriz, especialista em UX. A empresa aprovou um aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma reserva para despesas inesperadas. O orçamento de Marketing aumentou para R$ 110.000, retirando R$ 30.000 dessa reserva. Lucas passou a liderar o desenvolvimento do backend. Mariana alterou o horário preferido das reuniões para quartas-feiras às 10h.
```

## OBJETIVO

Identificar e chamar a ferramenta `update_slot` para as seguintES MUDANÇAS RELATIVAS:

1.  **Aporte Adicional à Reserva**
    -   **Frase**: "A empresa aprovou um aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma reserva para despesas inesperadas."
    -   **Tipo de Operação**: Adição (add)
    -   **Identificação**: "aporte adicional" = "Y was added to X"
    -   **Sujeito Esperado**: "reserva para despesas inesperadas" (ou o sujeito exato do cardápio que corresponde a isso)
    -   **Montante**: "R$ 60.000"
    -   **Relação Esperada**: "valor inicial" (ou uma relação apropriada)

2.  **Retirada da Reserva para Marketing**
    -   **Frase**: "O orçamento de Marketing aumentou para R$ 110.000, retirando R$ 30.000 dessa reserva."
    -   **Tipo de Operação**: Subtração (subtract)
    -   **Identificação**: "retirando" = "Y was taken from X"
    -   **Sujeito Esperado**: "reserva para despesas inesperadas" (ou o sujeito exato do cardápio que corresponde a isso)
    -   **Montante**: "R$ 30.000"
    -   **Relação Esperada**: "valor após retirada de r$ 30.000" (ou uma relação apropriada)

## INSTRUÇÕES PARA CHAMADA DE FERRAMENTAS

### O QUE SÃO MUDANÇAS RELATIVAS?

**APENAS estes padrões indicam mudanças relativas:**
- `'Y was added to X'` -> chame `update_slot` com `operation='add'`
- `'Y was taken from X'` -> chame `update_slot` com `operation='subtract'`

**NUNCA chame `update_slot` para valores absolutos como:**
- `'X is now Y'`
- `'X increased to Y'`
- `'X decreased to Y'`
- `'X = Y'`

### COMO IDENTIFICAR O SUJEITO CORRETO

**SEMPRE use sujeitos EXISTENTES no cardápio fornecido. NUNCA crie novos sujeitos.**

**Mapeamento de conceitos implícitos para este turno:**
- `'reserva para despesas inesperadas'` -> use o sujeito exato do cardápio que corresponde a isso
- `'orçamento de Marketing'` -> `'atlas|orçamento para marketing'`

### EXEMPLOS DE CHAMADAS ESPERADAS (em texto, não em JSON)

1.  Para o aporte adicional de R$ 60.000 na reserva:
    Chamar `update_slot` com subject='reserva para despesas inesperadas', relation='valor inicial', operation='add', amount='R$ 60.000'

2.  Para a retirada de R$ 30.000 da reserva para o marketing:
    Chamar `update_slot` com subject='reserva para despesas inesperadas', relation='valor após retirada de r$ 30.000', operation='subtract', amount='R$ 30.000'

### REGRAS FINAIS

1.  **SEM RESPOSTA DE TEXTO** - Apenas chamadas de ferramentas ou 'none'
2.  **Use EXATAMENTE os sujeitos do cardápio**
3.  **Siga os padrões de mapeamento de conceitos**
4.  **Nunca processe valores absolutos**
5.  **Se não houver mudanças relativas, responda 'none'

Message: {mensagem}

Known facts:
{cardapio}

Encontre as MUDANÇAS RELATIVAS em números e chame `update_slot` conforme as instruções acima."""

# --- Função para chamar o modelo ---
def chama_modelo(mensagem_usuario, cardapio_contexto, seed=42):
    """Chama o modelo com a instrução, o cardápio e a mensagem."""
    instrucao_formatada = SYS_DELTA_ESPECIFICA.format(mensagem=mensagem_usuario, cardapio=cardapio_contexto)

    corpo = {
        "model": MODELO,
        "stream": False,
        "messages": [
            {"role": "system", "content": instrucao_formatada},
            {"role": "user", "content": "Process the message and call update_slot if needed."}
        ],
        "tools": [TOOL_UPDATE],
        # "think" não é um parâmetro válido para /api/chat. O "pensamento" é inerente ao processamento.
        # A semente e temperatura podem ajudar na reprodutibilidade.
        "options": {"seed": seed, "temperature": 0}
    }

    requisicao = urllib.request.Request(
        URL,
        json.dumps(corpo).encode("utf-8"),
        {"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(requisicao, timeout=300) as resposta: # Aumentar timeout para 5 minutos
            return json.loads(resposta.read())
    except Exception as e:
        print(f"Erro na requisição: {e}")
        return None

# --- Execução do Teste ---
if __name__ == "__main__":
    print(f"Testando {MODELO} com a instrução específica para o turno 2...")
    print("-" * 20)
    print(f"Mensagem: {TURNO_2_TEXTO[:100]}...")
    print("-" * 20)
    print(f"Cardápio:\n{TURNO_1_CARDAPIO}")
    print("-" * 20)

    resposta = chama_modelo(TURNO_2_TEXTO, TURNO_1_CARDAPIO)

    if resposta:
        print("Resposta completa do modelo:")
        print(json.dumps(resposta, indent=2, ensure_ascii=False))

        message = resposta.get("message", {})
        tool_calls = message.get("tool_calls")

        if tool_calls:
            print("\n--- TOOL CALLS DETECTADAS ---")
            for i, call in enumerate(tool_calls):
                print(f"Tool Call {i+1}:")
                print(json.dumps(call, indent=2, ensure_ascii=False))
        else:
            print("\n--- NENHUMA TOOL CALL FOI DETECTADA ---")
            print(f"Content da resposta: {message.get('content', 'N/A')}")
            # Imprimir o "thinking" se existir, para depuração
            thinking = message.get('thinking')
            if thinking:
                print(f"Thinking da resposta: {thinking}")
    else:
        print("Falha ao obter resposta do modelo.")