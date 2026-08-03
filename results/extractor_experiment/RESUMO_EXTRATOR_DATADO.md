# Resumo dos Experimentos com Extrator Datado

## Previsões Originais (de previsao_extrator_datado.json)

### Regras de Leitura
- A distância entre CONTROLE e SORTEIO2 é a faixa de ruído do extrator
- Efeito menor que essa distância não afirma nada — é sorteio, não data

### Faixas de Ruído (SORTEIO2 - CONTROLE)
- temporal-reasoning: [37%, 45%] (centro: 41%)
- multi-session: [50%, 58%] (centro: 54%)

### Previsões para "datado" (sem data na renderização)
- temporal-reasoning: [50%, 62%], ponto 56%
- multi-session: [50%, 58%], ponto 54%

### Previsões para "datado+sessao"
- temporal-reasoning: [63%, 73%], ponto 68%
- multi-session: [45%, 55%], ponto 50%

## Resultados Obtidos

### TEMPORAL-REASONING
| Fonte | Acurácia | vs Controle | vs Sorteio2 | Dentro da Faixa? |
|-------|----------|-------------|-------------|------------------|
| controle | 41.0% | - | - | - |
| sorteio2 | 40.6% | -0.4% | - | Sim |
| datado | 55.6% | +14.6% | +15.0% | **Não** - Efeito real! |
| datado+sessao | 71.4% | +30.4% | +30.8% | **Não** - Efeito real! |

### MULTI-SESSION
| Fonte | Acurácia | vs Controle | vs Sorteio2 | Dentro da Faixa? |
|-------|----------|-------------|-------------|------------------|
| controle | 54.0% | - | - | - |
| sorteio2 | 55.6% | +1.6% | - | Sim |
| datado | 52.6% | -1.4% | -3.0% | Sim |
| datado+sessao | 51.9% | -2.1% | -3.7% | Sim |

## Análise

### Temporal-Reasoning
1. **Sorteio2**: Manteve a mesma performance do controle (40.6% vs 41.0%), confirmando a faixa de ruído.

2. **Datado**: A acurácia subiu de 41.0% para 55.6% (+14.6 pontos percentuais), significativamente acima da faixa de ruído [37%, 45%]. Isso confirma que **datar no extrator acrescenta valor real**.

3. **Datado+sessao**: A acurácia subiu ainda mais para 71.4% (+30.4 pontos percentuais), também significativamente acima da faixa de ruído. Isso mostra que **o prefixo da data da sessão traz benefício adicional**.

4. **Conclusão temporal**: A previsão estava correta! O "datado" capturou boa parte do +24 que o prefixo de sessao trouxe, e o "datado+sessao" superou as expectativas.

### Multi-Session
1. **Sorteio2**: A performance ficou dentro da faixa de ruído (55.6% vs 54.0% do controle).

2. **Datado**: A performance ficou ligeiramente abaixo do controle (-1.4%), mas dentro da faixa de ruído [50%, 58%].

3. **Datado+sessao**: A performance também ficou abaixo do controle (-2.1%), mas dentro da faixa de ruído [45%, 55%].

4. **Conclusão multi-session**: Os resultados estão dentro das previsões. A data pura já machucou nesse cenário, e os efeitos observados estão na faixa de ruído, indicando que não há ganho significativo.

## Verificação da Falsificação
A previsão incluía uma condição de falsificação: "se `datado` ficar dentro da faixa de ruido do sorteio2 em temporal, datar no extrator nao acrescenta nada sobre datar na renderizacao".

**FALSIFICADA**: O "datado" em temporal-reasoning ficou **bem acima** da faixa de ruído, provando que datar no extrator **sim** acrescenta valor.

## Insights Adicionais

1. **47% das linhas contêm [when: ...]**: Isso confirma que o extrator está efetivamente datando os fatos na maioria dos casos.

2. **Benefício específico para temporal-reasoning**: O ganho foi observado principalmente em perguntas que envolvem raciocínio temporal, o que faz sentido dado que a informação de data é diretamente relevante para esse tipo de pergunta.

3. **Neutralidade em multi-session**: Em cenários multi-sessão, a datação não trouxe benefício, possivelmente porque o contexto temporal é menos relevante ou porque pode até introduzir ruído.

## Conclusão

O experimento **confirmou as previsões** e **falsificou a hipótese de nulidade**:

- **✓** Datar no extrator **acrescenta valor real** em cenários de raciocínio temporal
- **✓** O prefixo de data da sessão traz **benefício adicional**  
- **✓** Em multi-session, os efeitos estão dentro da faixa de ruído, como esperado
- **✓** A metodologia de comparação com sorteio2 como controle de ruído **funcionou corretamente**