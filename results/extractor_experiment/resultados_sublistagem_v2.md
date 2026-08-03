# Sub-listagem ou erro de soma, v2 — a conta do próprio modelo. FECHOU: é entrada.

Previsão em `previsao_sublistagem_v2.json`, commitada antes (55175ee).
Código: `sonda_sublistagem_v2.py`. Custo: **ZERO chamadas** — as mesmas 113
respostas cruas da célula campeã (bm25 top-20, texto cru, enumerar v2, 2048
tokens, sem truncagem), 113 de 113 no `cache-leitor`, 0 sem a linha `ANSWER`.

O instrumento que o v1 não tinha: em vez de eu contar linhas de item, o código
avalia a aritmética que o **modelo escreveu** (`250 - 200 = 50`) e compara a
última linha de agregação do rascunho (`Total: 2`) com a linha `ANSWER`.

## As duas guardas passaram (o v1 morreu na equivalente da primeira)

| guarda | barra | medido | |
|---|---|---|---|
| instrumento: acertos com traço acusados de conta_falha | ≤ 15% | 1 de 52 = **2%** | PASSA |
| objeto: erros sem traço de agregação | ≤ 50% | 9 de 28 = **32%** | PASSA |

O único acerto acusado (`4adc0475`) é um subtotal intermediário ("Total
assists: 2") que a regra da última linha pegou; a resposta 5 soma gols+assists.
Ruído de instrumento declarado, 1 caso.

## A partição (28 erros numéricos, critério primário sem corretor)

| balde | n | fração dos decomponíveis |
|---|---|---|
| conta do modelo falha (soma) | **0** | **0%** |
| conta fiel, entrada errada (lista) | **19** | **100%** |
| sem traço — indecomponível | 9 | fora |

- As 113 respostas contêm **33 linhas de conta explícitas; todas as 33 passam
  na reavaliação por código**. O modelo não erra a aritmética que mostra.
- Em todos os 19 erros decomponíveis a linha `ANSWER` copia fielmente a
  agregação final do rascunho. O número errado já estava pronto **antes** da
  conta: lista curta, item duplicado (`28dc39ac` soma o mesmo jogo duas vezes:
  30+30+25+70+10+5 = 170, gabarito 140) ou valor errado.
- Direção nas entradas erradas: 8 de 19 para baixo = 42% — bate com os 39%
  globais da campeã, não com os 61% das células de linha de fato (já explicado
  pela guarda-varredura do v1: subcontagem é função da cobertura).

## Barra e previsões

**A barra passou**: a hipótese morreria se conta_falha ≥ 25% dos decomponíveis;
deu **0%**. Previsto 8% [0–20%].

| previsão | ponto (faixa) | medido | |
|---|---|---|---|
| conta_falha | 8% [0–20%] | 0% | dentro |
| entrada_errada | 92% [80–100%] | 100% | dentro |
| sem traço nos erros | 4 [0–12] | 9 | dentro |
| sem traço nas 113 | 15 [3–40] | **42** | **FORA** — subestimei quantos rascunhos agregam de cabeça |
| acertos acusados | 2% [0–15%] | 2% | dentro |
| direção p/ baixo em entrada | 40% [15–65%] | 42% | dentro |

A única sub-previsão fora da faixa é lateral (quantos rascunhos mostram a conta)
e conservadora por construção: sem traço vai para fora da partição, nunca para
um lado.

## O que isso decide

Somar por código **não compra nada** na célula campeã: não existe um único erro
de soma para consertar. Os 19 erros decomponíveis são todos de **entrada** —
consistente com o que a decomposição já dizia: os 12 pontos até o teto de 82%
são busca/cobertura, e o rascunho mostra também o modo de falha para cima
(evidência duplicada somada duas vezes). Nenhum conserto é proposto neste braço.
