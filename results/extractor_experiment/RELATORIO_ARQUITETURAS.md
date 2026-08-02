# Estado do sistema — 2026-08-02

**Régua: corretor V3.** Toda tabela abaixo é V3 com o `substring_match_relaxed` ao
lado. Números publicados antes de 2026-08-02 usam a V1 e **não são comparáveis
linha a linha** com estes.

## A primeira medição ponta a ponta

Todo "estado do projeto" publicado antes de hoje era um **envelope**: o melhor
braço de cada categoria somado à mão, com o rótulo do benchmark na mesa. Isto é
uma rodada só, roteando por forma da pergunta, sem ver a categoria.

| categoria | n | corretor V3 | matcher | teto de oráculo |
|---|---:|---:|---:|---:|
| single-session-assistant | 56 | **56 = 100%** | 80% | 55 = 98% |
| multi-session | 133 | **115 = 86%** | 59% | — |
| single-session-user | 70 | **63 = 90%** | 70% | 65 = 93% |
| temporal-reasoning | 133 | **113 = 85%** | 32% | 124 = 93% |
| **TOTAL sem preferência** | **392** | **347 = 89%** | | |
| single-session-preference | 30 | 14 = 47% | 10% | 17 = 57% |

`resultados_e2e.json`. Preferência fica **fora do total**: três redações do mesmo
juiz dão 12%, 34% e 31% com o sistema parado, e o matcher invariante diz 10%.

### A configuração, por rota

| rota | n | memória | leitor |
|---|---:|---|---|
| contagem | 135 | texto cru, top-20 **denso** (qwen3/trecho) | enumerar v2 + raciocínio + licença de abstenção |
| temporal | 129 | texto cru **datado**, top-20 BM25 | leitor do projeto + raciocínio |
| tronco | 158 | texto cru, top-5 BM25 | leitor do projeto + raciocínio |

O gatilho é regex sobre o texto da pergunta, em código, sem nenhum rótulo do
benchmark. Custa 2 perguntas contra saber a categoria (311 contra 313, medido).

**O custo do roteamento, medido:** temporal faz 118/133 isolada e 113/133 no
sistema; user faz 65/70 isolada e 63/70 no sistema. Sete perguntas são arrancadas
da configuração de casa pelo gatilho de forma. É o preço de existir como sistema
em vez de envelope.

## Os quatro mecanismos que a sessão estabeleceu

**1. Texto cru lê melhor que linha de fato — nas quatro categorias.**

| | ganho |
|---|---:|
| contagem | +13 |
| temporal | +18 |
| assistant | +4 |
| user | +2 |

A memória de fatos comprime bem e lê mal. O que ela compra é caber: 600 palavras
contra 9 mil. Onze intervenções tentaram melhorar o lado comprimido e renderam
+6 líquido; abandonar a compressão rendeu +37.

**2. Raciocínio rende conforme a qualidade da evidência.**

| evidência | ganho do raciocínio |
|---|---:|
| linha de fato datada (temporal) | +6 |
| texto cru datado (temporal) | +23 |
| texto cru BM25 (contagem) | +2 |
| texto cru denso (contagem) | +4 |

**3. Busca densa serve onde a evidência está espalhada, e só lá.**

| | cobertura BM25 | cobertura densa | acerto |
|---|---:|---:|---:|
| contagem (2,6 sessões de ouro) | 79% | 90% | **+7** |
| temporal (evidência concentrada) | 94% | 96% | −1 |

Replicado em duas réguas na contagem, +7 nas duas, e com **menos** texto.

**4. A régua move mais que o sistema em preferência.** V1 12%, V2 34%, V3 31%,
matcher 11% — com o sistema parado.

## O que foi falsificado hoje

| braço | resultado |
|---|---|
| corretor V2 (chave na pergunta) | régua ficou frouxa: 131 viradas F→V contra 5 V→F |
| corretor V3 | fecha a espingarda, **não** fecha a especulação por conhecimento de mundo |
| texto cru na preferência | matcher +0 — a evidência nunca foi o gargalo lá |
| split contagem por tipo de operação | li sinal num −2 abaixo do piso de ruído; a confirmatória matou |
| denso em temporal | −1 |
| datar a rota de contagem | −4, **e o dano das datas não é competição por orçamento** |
| licença de abstenção nas duas rotas | +3 na contagem, −1 em temporal |

Sobre as datas, o resultado que fecha três medições: prefixo em linha de fato a
600 palavras deu −9; a 2000 palavras deu −3; cabeçalho de sessão em 35 mil
palavras de texto cru deu −4. Orçamentos que variam 58 vezes, o mesmo sinal.
Datar atrapalha quem conta, e não por falta de espaço.

## O teto, e por que 100% não existe aqui

Com a **evidência perfeita** — texto das sessões que contêm a resposta, sem
extração, com raciocínio — o teto é 93% em temporal, 86% na contagem, 93% em
user, 98% em assistant, 57% em preferência.

Restam **66 perguntas sem critério de acerto satisfazível**:

- **36** põem a alternativa numa segunda frase que o comparador lexical colapsa;
- **30** têm por gabarito uma régua de 58 palavras descrevendo o que o usuário
  preferiria. Régua não é resposta, e nenhuma arquitetura acerta uma régua.

**Correção registrada:** durante a sessão eu contei 24 perguntas de abstenção
entre as inscoráveis. Estava errado — o corretor V3 aceita recusa contra gabarito
de abstenção em 41 de 47, e o que falhava era o sistema. Com a licença ligada, o
leitor acerta 15 de 16 delas. As 90 viraram 66.

As duas mudanças que tornariam 100% definível são de **contrato de pontuação**,
não de arquitetura, e invalidam a comparabilidade de todo número deste
repositório:

1. rubrica para gabarito-régua, em vez de comparação com uma resposta que não existe;
2. gatilho de abstenção por rota, já que a forma da pergunta não a distingue.

## Custo

| rota | palavras de entrada por pergunta |
|---|---:|
| contagem | 35 925 |
| temporal | 35 244 |
| tronco | 9 472 |

Contra 599 do tronco de julho. A acurácia subiu de 56% para 89% nas categorias
mensuráveis; o custo de leitura subiu ~50x. **Essa troca não foi otimizada** — foi
medida uma vez em cada extremo, e o meio da curva está aberto.
