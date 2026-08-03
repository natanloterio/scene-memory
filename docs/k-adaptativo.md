# `k` adaptativo por confiança da busca — não paga acerto, paga 44% do custo

Investigação local, zero chamadas de modelo. Declaração e barra escritas antes.

## A tensão que motivou, e que se dissolveu

Havia dois resultados aparentemente em conflito: a curva de `k` sobe sempre
(104, 109, 114, 118 do top-5 ao acervo), mas nas 17 erradas de temporal o BM25
já ranqueia o ouro no topo. A leitura proposta era "mais contexto ajuda a
população por cobertura e atrapalha a subpopulação onde a busca já acertou".

**Não é isso.** A posição mediana da primeira sessão de ouro é **0 em todos os
grupos** — é a linha de base do benchmark, não uma propriedade dos erros.

| grupo | n | 1ª de ouro | ÚLTIMA de ouro | ouro completo no top-5 |
|---|---:|---:|---:|---:|
| acertam nas duas configurações | 364 | 0 | 1 | 83% |
| **as 17 erradas de temporal** | 17 | **0** | **4** | **53%** |
| todas | 422 | 0 | 1 | 79% |

Onde os erros diferem é na posição da **última** sessão de ouro e na cobertura
completa. Nas erradas o ouro está mais **espalhado** — elas precisam de mais `k`,
não de menos.

A leitura correta: **mais contexto ajuda onde a busca é fraca e é neutro onde ela
é forte.** Não existe termo de dano. Por isso os dois resultados nunca se
contradisseram.

## O teto duro

|  | acervo certo | acervo errado |
|---|---:|---:|
| controle certo | 364 | **11 quebras** |
| controle errado | **21 viradas** | 26 |

**Qualquer política que escolha entre as duas configurações está presa a
396/422** — o acervo já entrega 385, e as 11 quebras são todo o resto. Por rota:
contagem 6, tronco 3, recomendação 1, **temporal 1**.

## O mecanismo de acerto está morto

Varrendo **todos** os limiares possíveis de três sinais de confiança — o melhor
caso concebível, com o limiar escolhido no resultado:

| sinal | melhor limiar | contra permutação (sinal embaralhado, mesmo direito de escolher) |
|---|---|---|
| `sep1` | 386 (+1) | real no percentil **49** |
| `sep_cauda` | 386 (+1) | real no percentil **51** |

O direito de escolher um limiar em 422 pontos vale +1 sozinho. Os sinais
entregam exatamente isso e nada mais.

## O que sobrevive: custo

| política | acerto | palavras lidas |
|---|---:|---:|
| tudo controle | 375 | 11,9 M (36%) |
| **terço menos confiante ao acervo** | **386** | **18,7 M (56%)** |
| metade menos confiante ao acervo | 386 | 22,1 M (66%) |
| tudo acervo | 385 | 33,3 M (100%) |

Validado nos dois sentidos:
- **terço aleatório** do mesmo tamanho: média 378,3, p95 383 — o real (386) está
  no percentil **99,7**;
- **controle negativo**, terço *mais* confiante ao acervo: **377**, o piso.

É um platô estável entre 33% e 50% de encaminhamento, não um pico frágil.

**O sinal não sabe comprar acerto, mas sabe onde a leitura cara é desperdício.**

## Limites

Falsifica confiança derivada de **BM25** — que era o que tornava a ideia barata.
Um sinal diferente (denso, seletor, o próprio leitor) não foi testado, mas o teto
de +11 limita a família inteira. Uma amostragem por célula, e a bancada tem
instabilidade documentada de ±2; o resultado de custo (−44%) está muito fora
disso, os de acerto não.
