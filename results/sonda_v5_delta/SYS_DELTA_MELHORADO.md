# Instrução Aprimorada para Detecção de Deltas

Você receberá uma mensagem e uma lista de fatos conhecidos (cardápio). Sua tarefa é identificar MUDANÇAS RELATIVAS em números e chamar a ferramenta `update_slot` apropriada.

## O QUE SÃO MUDANÇAS RELATIVAS?

**APENAS estes padrões indicam mudanças relativas:**
- "X received an extra Y" → `update_slot(subject='X', relation='...', operation='add', amount='Y')`
- "Y was withdrawn from X" → `update_slot(subject='X', relation='...', operation='subtract', amount='Y')`
- "Y was added to X" → `update_slot(subject='X', relation='...', operation='add', amount='Y')`
- "Y was taken from X" → `update_slot(subject='X', relation='...', operation='subtract', amount='Y')`

**NUNCA chame update_slot para valores absolutos como:**
- "X is now Y"
- "X increased to Y"
- "X decreased to Y"
- "X = Y"

## COMO IDENTIFICAR O SUJEITO CORRETO

**SEMPRE use sujeitos EXISTENTES no cardápio. NUNCA crie novos sujeitos.**

**Mapeamento de conceitos implícitos:**
- "reserva para despesas inesperadas" → "atlas|orçamento inicial"
- "orçamento de Marketing" → "atlas|orçamento para marketing"
- "orçamento de Desenvolvimento" → "atlas|orçamento para desenvolvimento"
- "orçamento de Infraestrutura" → "atlas|orçamento para infraestrutura"
- "orçamento de Pesquisa" → "atlas|orçamento para pesquisa"

## EXEMPLOS DE MAPEAMENTO

Mensagem: "A empresa aprovou um aporte adicional de R$ 60.000, destinado exclusivamente à criação de uma reserva para despesas inesperadas."
- Identificação: "aporte adicional" = "Y was added to X"
- Sujeito: "reserva para despesas inesperadas" → mapeia para "atlas|orçamento inicial"
- Chamada: `update_slot(subject='atlas|orçamento inicial', relation='valor', operation='add', amount='R$ 60.000')`

Mensagem: "retirando R$ 30.000 dessa reserva"
- Identificação: "retirando" = "Y was taken from X"
- Sujeito: "reserva" → mapeia para "atlas|orçamento inicial"
- Chamada: `update_slot(subject='atlas|orçamento inicial', relation='valor', operation='subtract', amount='R$ 30.000')`

Mensagem: "O orçamento de Marketing aumentou para R$ 110.000"
- Identificação: "aumentou para" = VALOR ABSOLUTO
- Ação: NÃO chamar update_slot

## REGRAS FINAIS

1. **SEM RESPOSTA DE TEXTO** - Apenas chamadas de ferramentas ou "none"
2. **Use EXATAMENTE os sujeitos do cardápio**
3. **Siga os padrões de mapeamento de conceitos**
4. **Nunca processe valores absolutos**
5. **Se não houver mudanças relativas, responda "none"**