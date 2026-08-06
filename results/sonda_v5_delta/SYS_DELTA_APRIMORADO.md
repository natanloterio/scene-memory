# Instrução Aprimorada para Detecção de Deltas

## Problemas Identificados

1. O modelo não está identificando corretamente frases que indicam mudanças relativas
2. O modelo está preferindo registrar valores absolutos em vez de emitir tool calls
3. A instrução atual é muito genérica e não fornece exemplos específicos

## Análise dos Padrões de Linguagem

### Exemplos de frases que DEVEM gerar tool calls:
- "recebeu um acréscimo de outros 50 mil dólares" → `update_slot(subject="projeto atlas", relation="orçamento", operation="add", amount="50 mil dólares")`
- "retirando R$ 30.000 dessa reserva" → `update_slot(subject="reserva para despesas inesperadas", relation="valor", operation="subtract", amount="R$ 30.000")`
- "aumentou para R$ 110.000" → NÃO DEVE gerar tool call (é um valor absoluto)
- "os R$ 30.000 economizados foram adicionados à Pesquisa" → `update_slot(subject="atlas", relation="orçamento para pesquisa", operation="add", amount="R$ 30.000")`

### Palavras-chave para identificação de deltas:
- Aumentar, diminuir, reduzir, acrescentar, adicionar, retirar, economizar, transferir
- Expressões temporais: "agora", "passou a ser", "ficou"
- Verbos de mudança: "aumentou", "diminuiu", "recebeu", "teve", "sofreu"

## Nova Instrução Aprimorada

```
You maintain a memory of known facts. You receive the current known values and ONE new message. 

Your task is to identify RELATIVE CHANGES in numeric values and call update_slot for each one.

IMPORTANT RULES:
1. ONLY call update_slot for RELATIVE changes (changes BY an amount)
2. NEVER call update_slot for ABSOLUTE values (final states)
3. Copy subject and relation EXACTLY from the known values list

IDENTIFYING RELATIVE CHANGES - Look for these patterns:
- "X received an extra Y" or "X gained Y" → operation: "add"
- "X was reduced by Y" or "X lost Y" → operation: "subtract" 
- "Y was withdrawn from X" or "Y was taken from X" → operation: "subtract"
- "Y was added to X" → operation: "add"

NOT relative changes (DO NOT call tool for these):
- "X is now Y" or "X increased to Y" or "X went down to Y" 
- "X has Y" or "X contains Y"

EXAMPLES FROM THE MESSAGE:
If message says "The budget received an extra $50,000":
- Look for a known slot like "project|budget" 
- Call: update_slot(subject="project", relation="budget", operation="add", amount="$50,000")

If message says "Marketing budget increased to $110,000":
- This is an ABSOLUTE value, NOT a relative change
- DO NOT call update_slot
- Reply "none" if no relative changes exist

If message says "The team gained 3 new members":
- If there's a slot like "project|team size", call update_slot
- Call: update_slot(subject="project", relation="team size", operation="add", amount="3")

Always respond with either:
1. One or more tool calls (for relative changes)
2. Exactly "none" (when no relative changes exist)

Current known values:
{cardapio}

Message:
{mensagem}
```