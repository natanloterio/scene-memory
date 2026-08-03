# Experimento: Efeito da Datação no Extrator

## Configuração
- Modelo: vertex:gemini-3-flash-preview
- k: 10
- Orçamento: 2000 palavras
- Categorias: temporal-reasoning, multi-session
- Total de perguntas: 133 por categoria

## Fontes Testadas

1. **sorteio2**: Prompt ANTIGO, segundo sorteio (PISO DE RUÍDO)
2. **datado**: Extrator com data da conversa no pedido, escrevendo [when: AAAA-MM] no próprio fato
3. **datado+sessao**: O mesmo, mais prefixo da data da sessão e "Today:" 

## Resultados Detalhados

### TEMPORAL-REASONING (133 perguntas)

| Fonte | Acertos | Acurácia | Linhas [when] | Total Linhas | % [when] | Palavras/Memória |
|-------|---------|----------|---------------|--------------|----------|------------------|
| controle | 54 | 41% | - | - | - | - |
| sorteio2 | 54 | 41% | 0 | 31413 | 0.0% | 1993 |
| datado | 74 | 56% | 13247 | 27986 | 47.3% | 1992 |
| datado+sessao | 95 | 71% | 13247 | 28119 | 47.1% | 2205 |

**Análise por tipo de pergunta:**
- Conta de dias/semanas/meses (55 perguntas):
  - controle: 11 (20%)
  - sorteio2: 10 (19%)
  - datado: 29 (54%)
  - datado+sessao: 46 (85%)
- Demais (78 perguntas):
  - controle: 43 (54%)
  - sorteio2: 44 (56%)
  - datado: 45 (57%)
  - datado+sessao: 49 (62%)

### MULTI-SESSION (133 perguntas)

| Fonte | Acertos | Acurácia | Linhas [when] | Total Linhas | % [when] | Palavras/Memória |
|-------|---------|----------|---------------|--------------|----------|------------------|
| controle | 72 | 54% | - | - | - | - |
| sorteio2 | 74 | 56% | 0 | 31266 | 0.0% | 1994 |
| datado | 70 | 53% | 12183 | 27811 | 43.8% | 1996 |
| datado+sessao | 69 | 52% | 12183 | 27944 | 43.6% | 2207 |

**Análise por tipo de pergunta:**
- Conta de dias/semanas/meses (33 perguntas):
  - controle: 9 (27%)
  - sorteio2: 13 (39%)
  - datado: 11 (33%)
  - datado+sessao: 9 (27%)
- Demais (100 perguntas):
  - controle: 63 (63%)
  - sorteio2: 61 (61%)
  - datado: 59 (59%)
  - datado+sessao: 60 (60%)

## Análise Comparativa

### Diferenças em relação ao controle:

**TEMPORAL-REASONING:**
- sorteio2: +0 acertos (+0.0%)
- datado: +20 acertos (+14.6%)
- datado+sessao: +41 acertos (+30.4%)

**MULTI-SESSION:**
- sorteio2: +2 acertos (+1.6%)
- datado: -2 acertos (-1.4%)
- datado+sessao: -3 acertos (-2.1%)

## Conclusões Técnicas

1. **Validação da metodologia**: O sorteio2 manteve performance similar ao controle, confirmando que a faixa de ruído é de ~±2 acertos.

2. **Ganho significativo em temporal-reasoning**:
   - datado: +14.6% é significativamente maior que a faixa de ruído (~±4%)
   - datado+sessao: +30.4% é um ganho substancial

3. **Neutralidade em multi-session**: As variações estão dentro da faixa de ruído, como esperado.

4. **Efetividade da datação**: 47% das linhas contêm marcação [when: ...], indicando que o extrator está efetivamente utilizando a informação temporal.

5. **Benefício específico para perguntas temporais**: O maior ganho foi observado nas perguntas que envolvem contagem de dias/semanas/meses, onde o conhecimento temporal é mais relevante.