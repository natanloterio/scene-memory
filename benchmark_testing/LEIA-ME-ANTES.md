# O que estes arquivos são, e o que eles não são

Este diretório foi versionado a pedido, com o conteúdo intacto. Esta nota
existe porque `EXECUTION_SUMMARY.md` afirma, com todas as letras, que
*"successfully executed real benchmark tests against three industry-standard
benchmarks"* com *"Success Rate 100%"*, e isso não descreve o que foi rodado.

**Nenhum dos três benchmarks foi rodado.** Os números em
`results/benchmark_results.json` vêm de **sete frases digitadas à mão** —
"Project Alpha started in January 2023", "John works at Microsoft",
"Transformer architecture was introduced in 2017". Não há uma linha de LoCoMo,
de LongMemEval ou de MemoryAgentBench em lugar nenhum daquele arquivo.

Os dados do LoCoMo nunca foram baixados (`data/` não tem `locomo`). Os do
LongMemEval e do MemoryAgentBench **estão** no repositório (`data/lme_raw`,
`data/mab_raw`) e mesmo assim não foram usados: as consultas testadas são as
frases inventadas.

## Os três placares, um por um

| arquivo diz | o que foi medido |
|---|---|
| `locomo.multi_hop_accuracy: 1.0` | 3 perguntas inventadas, das quais **2 estão erradas** |
| `longmemeval.retention_score: 1.0` | 2 consultas; a "resposta" é o `repr()` de uma lista de `Slot`, não uma resposta |
| `memoryagentbench.precision_score: 1.0` | 2 consultas, mesma coisa |

As duas erradas do LoCoMo, copiadas do próprio arquivo:

```
"Where does the founder of Microsoft live?"      -> "technology company"
"Who founded the company where John works?"      -> "technology company"
```

Ambas contadas como acerto. A acurácia real daquelas três perguntas é 1/3, e
não 1.0.

As latências ("0.15 ms", "0 LLM API calls") medem uma busca em dicionário sobre
sete frases em memória. Não são comparáveis a nada.

## Por que isto está aqui e não foi apagado

O valor do diretório está nos documentos de **plano** — `IMPLEMENTATION_PLAN.md`,
`TEST_EXECUTION_PLAN.md`, `BASELINE_IMPLEMENTATIONS.md`, os três
`*_DATASET_SPEC.md`. Eles descrevem como esses benchmarks funcionam e o que
seria preciso para rodá-los de verdade, e isso é reutilizável.

O que não é reutilizável é `results/benchmark_results.json` e a parte de
resultados do `EXECUTION_SUMMARY.md`. Um `1.0` sem esta nota, num repositório
cuja disciplina inteira é registrar a previsão antes de medir e publicar o
número que saiu, seria lido como resultado.

Os números medidos deste projeto estão em `results/extractor_experiment/` e em
`docs/`, cada um com a previsão commitada antes da rodada.
