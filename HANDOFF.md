# Handoff — 2026-08-02

Estado, o que está medido, e onde continuar. Tudo abaixo é reprodutível: cada
número tem um braço, e cada braço tem uma previsão commitada **antes** da rodada.

## Onde o sistema está

Critério: o corretor **oficial** do LongMemEval (`xiaowu0162/LongMemEval`,
`get_anscheck_prompt`), transcrito verbatim em
`results/extractor_experiment/corretor_oficial.py`. Os números abaixo são
comparáveis com a literatura; os anteriores a 2026-08-02 usam um corretor
próprio (V1) e **não são**.

| categoria | nosso | Mastra gpt-4o | Mastra gpt-5-mini |
|---|---:|---:|---:|
| single-session-assistant | **100%** (56/56) | 82,1% | 94,6% |
| knowledge-update | 88,5% (69/78) | 85,9% | 96,2% |
| single-session-preference | 87% (26/30) | 73,3% | 100% |
| single-session-user | 91% (63/70) | 98,6% | 95,7% |
| multi-session | 86% | 79,7% | 87,2% |
| temporal-reasoning | 86% (114/133) | 85,7% | 95,5% |
| **agregado não ponderado** | **89,8%** | 84,23% | 94,87% |

`444/500 = 89%` micro. Em julho, sob o mesmo critério: **55%**.

Referências: RAG ingênuo 52% · Zep 71,2% · melhor RAG do paper 72% ·
Oracle GPT-4o 82,4% · Emergence AI 86%.

## A arquitetura

Seis rotas escolhidas por **forma da pergunta**, em código, sem olhar o rótulo
do benchmark. Precisão do despacho: custa 2 perguntas contra saber a categoria.

| rota | memória | leitor |
|---|---|---|
| contagem | texto cru top-20 **denso** (qwen3/trecho) | enumerar v2 + raciocínio + licença de abstenção |
| temporal | texto cru **datado** top-20 BM25 | leitor do projeto + raciocínio |
| knowledge-update | **híbrido**: sumário de fatos datado (2000 pal.) + texto cru top-20 | leitor do projeto + raciocínio |
| recomendação | texto cru top-5 | **prompt v2** de recomendação (gatilho `can you suggest` etc.) |
| tronco | texto cru top-5 | leitor do projeto + raciocínio |

Custo: ~36 mil palavras de entrada por pergunta. **O joelho da curva está em
k=5**: 76% na contagem por 10 mil palavras, 3,4× mais barato.

## As cinco leis medidas

1. **Texto cru lê melhor que linha de fato** — +11 a +18 em cinco categorias.
   E **perde por 28** em knowledge-update, onde o trabalho é escolher entre
   versões do mesmo fato. A arquitetura certa é rotear, não escolher.
2. **Instrução global custa mais do que compra** — cinco medições: enumerar v1
   −15, licença v1 −6, licença v2 −13, conferência de identidade −3.
   **Instrução com gatilho por forma paga**: enumerar +6, recomendação +5.
3. **Raciocínio rende conforme a evidência** — +6 sobre linha de fato, +23
   sobre texto cru, mesmas perguntas.
4. **Busca densa serve onde a evidência está espalhada** — +7 na contagem
   (cobertura 79%→90%), −1 em temporal (94%→96%). Não é upgrade global.
5. **O modelo leitor não é alavanca simples aqui** — contagem −2, preferência
   −5, KU +3 com `gemini-2.5-pro`. Mas a Mastra ganha +10,5 pontos trocando
   gpt-4o por gpt-5-mini na mesma arquitetura. Contradição não resolvida.

## Onde continuar, em ordem

**1. Temporal (+13 para bater a Mastra).** O alvo é 127/133 e o teto de oráculo
medido é **124** — o alvo está acima da evidência perfeita. Duas categorias já
furaram os próprios tetos hoje (assistant e preference), então o teto está
subestimado. O próximo passo é **investigação de medição**: por que o oráculo
erra 9, e quantos desses são artefato. Não é mais um prompt.

**2. A curva de custo, aplicada.** O joelho está medido só na contagem. Medir
nas outras cinco rotas e escolher o ponto de operação transforma o resultado em
sistema utilizável. Barato, sem infraestrutura.

**3. O `+3` do leitor pro em KU** está na borda do legível e precisa de sorteio
independente. Não confirmado.

## O que NÃO refazer

Vinte e nove braços rodaram; doze pagaram. Falsificados e documentados:

mais busca (k=5→20) ~0 · acervo inteiro −1 · mais orçamento ~0 · escopo perfeito
0 · união de sorteios −1 · classe no fato −1 · datas em multi-sessão −3/−9 ·
citação no lugar da tripla +1 (conserta 12, quebra 11) · ranquear pela frase −6
· varredura em duas passadas −5 · localizador por fatos 31% vs 51% · seletor LLM
+0 · auto-consistência +2 · sub-listagem (instrumento inválido) · rubrica ≡ V3 ·
denso em temporal −1 · datar a contagem −4 · modelo maior −2 · híbrido na
contagem −13 · gatilho alargado em preferência +0 · conferência de identidade −3
· sub-rota de duração em temporal (arriscaria 13 por 4)

## A disciplina, que é o ativo

Toda medição tem: previsão em `previsao_*.json` **commitada antes**, barra
numérica de falsificação, regras de leitura declaradas antes, e guardas que
falham alto. Cinco erros meus foram pegos por essas guardas hoje. Braço
falsificado é publicado com o mesmo destaque que braço que pagou.

**O padrão mais caro do dia:** quatro vezes classifiquei trabalho meu como
limite do benchmark — abstenção, preferência, gabaritos multi-frase,
knowledge-update. Nas quatro estava errado, e três viraram consertos. Dois
ultrapassaram o próprio teto medido. Antes de escrever "isso é limite da
tarefa", rode a medição barata que separa limite externo de falha do sistema.

## Arquivos

- `results/extractor_experiment/RELATORIO_ARQUITETURAS.md` — relatório consolidado
- `results/extractor_experiment/corretor_oficial.py` — o juiz oficial, verbatim
- `results/extractor_experiment/roteador.py` — as rotas por forma
- `docs/workflow-arquiteturas.html` — o fluxo de exploração, em diagrama
- tag `lme-88` — o estado anterior a preferência v2
- `benchmark_testing/LEIA-ME-ANTES.md` — por que aqueles 100% não são resultados
